"""Deterministic Playwright discovery and execution. No generated Python is executed."""
import hashlib
import json
import os
import re
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from urllib.parse import urldefrag, urljoin, urlparse

from . import db

POOL = ThreadPoolExecutor(max_workers=2, thread_name_prefix="qa-worker")
SCHEDULE_LOCK = Lock()
MAX_PAGES = min(150, max(1, int(os.environ.get("QA_MAX_PAGES", "40"))))
MAX_DEPTH = min(8, max(0, int(os.environ.get("QA_MAX_DEPTH", "3"))))
EVIDENCE = db.DATA_DIR / "evidence"
EVIDENCE.mkdir(parents=True, exist_ok=True)
VALID_ACTIONS = {
    "navigate", "assert_title_contains", "assert_text",
    "assert_locator_visible", "assert_url_contains", "assert_value",
    "fill", "click", "assert_attribute", "assert_http_status",
    "assert_metric_numeric"
}
SKIP_ROUTES = ("logout", "signout", "delete", "remove", "destroy", "unsubscribe")


def validate_url(url):
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Only http(s) addresses without embedded credentials are supported")
    return url.rstrip("/") if parsed.path == "/" else url


def normalized(url, root):
    try:
        url = urldefrag(urljoin(root, url))[0]
        parsed, base = urlparse(url), urlparse(root)
        if (parsed.scheme, parsed.netloc) != (base.scheme, base.netloc):
            return None
        if any(part in parsed.path.lower() for part in SKIP_ROUTES):
            return None
        return url
    except ValueError:
        return None


def block_external(route, root):
    """Fail closed on requests outside the registered origin."""
    target, base = urlparse(route.request.url), urlparse(root)
    if (target.scheme, target.netloc) == (base.scheme, base.netloc):
        route.continue_()
    else:
        route.abort()


def _browser():
    from playwright.sync_api import sync_playwright
    return sync_playwright


def extract_page(page, root, role, depth):
    title = page.title()
    headings = page.locator("h1,h2,h3").all_text_contents()[:20]
    links = page.locator("a[href]").evaluate_all(
        "(nodes) => nodes.slice(0,300).map(n=>({text:(n.innerText||'').trim().slice(0,100),href:n.getAttribute('href')}))"
    )
    controls = page.locator("input,textarea,select,button,[role=button]").evaluate_all(
        """(nodes) => nodes.slice(0,100).map(n=>({
            tag:n.tagName.toLowerCase(),type:n.getAttribute('type')||'',
            name:n.getAttribute('name')||'',id:n.id||'',
            testid:n.getAttribute('data-testid')||'',
            text:(n.innerText||n.getAttribute('aria-label')||'').trim().slice(0,90),
            placeholder:n.getAttribute('placeholder')||''
        }))"""
    )
    metrics = page.locator("[data-qa-value]").evaluate_all(
        """(nodes) => nodes.slice(0,100).map(n=>({
           key:n.getAttribute('data-qa-value'),value:(n.textContent||'').trim().slice(0,250)
        }))"""
    )
    return {
        "url": page.url, "title": title, "headings": headings,
        "links": links, "controls": controls, "metrics": metrics,
        "role": role, "depth": depth
    }


def discover(discovery_id, role="anonymous"):
    discovery = db.one("SELECT * FROM discoveries WHERE id=?", (discovery_id,))
    if not discovery:
        return
    app = db.one("SELECT * FROM applications WHERE id=?", (discovery["application_id"],))
    root = validate_url(app["base_url"])
    output, queue, visited = [], deque([(root, 0)]), set()
    try:
        with _browser()() as playwright:
            browser = playwright.chromium.launch(headless=True)
            context_args = {"ignore_https_errors": False, "service_workers": "block"}
            if role != "anonymous":
                if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", role):
                    raise ValueError("Invalid role name")
                state = db.DATA_DIR / "states" / (role + ".json")
                if not state.is_file():
                    raise ValueError("Role state file not found: " + role)
                context_args["storage_state"] = str(state)
            context = browser.new_context(**context_args)
            context.route("**/*", lambda route: block_external(route, root))
            page = context.new_page()
            db.execute("UPDATE discoveries SET status='running' WHERE id=?", (discovery_id,))
            while queue and len(output) < MAX_PAGES:
                url, depth = queue.popleft()
                if url in visited or depth > MAX_DEPTH:
                    continue
                visited.add(url)
                try:
                    response = page.goto(url, wait_until="domcontentloaded", timeout=22000)
                    entry = extract_page(page, root, role, depth)
                    entry["http_status"] = response.status if response else None
                    entry["discovery_error"] = None
                    output.append(entry)
                    if depth < MAX_DEPTH:
                        for link in entry["links"]:
                            next_url = normalized(link.get("href") or "", root)
                            if next_url and next_url not in visited:
                                queue.append((next_url, depth + 1))
                except Exception as exc:
                    output.append({
                        "url": url, "title": "", "headings": [], "links": [],
                        "controls": [], "metrics": [], "role": role, "depth": depth,
                        "discovery_error": str(exc)[:400]
                    })
            browser.close()
        db.execute("UPDATE discoveries SET status='completed',finished_at=?,pages_json=? WHERE id=?",
                   (db.now(), db.dumps(output), discovery_id))
        db.audit("system", "discovery.completed", {"discovery_id": discovery_id, "pages": len(output)})
    except Exception as exc:
        db.execute("UPDATE discoveries SET status='failed',finished_at=?,pages_json=?,error=? WHERE id=?",
                   (db.now(), db.dumps(output), str(exc)[:1500], discovery_id))


def safe_selector(control):
    testid = control.get("testid") or ""
    if re.fullmatch(r"[A-Za-z0-9_.:-]{1,90}", testid):
        return '[data-testid="' + testid + '"]'
    ident = control.get("id") or ""
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,80}", ident):
        return "#" + ident
    name = control.get("name") or ""
    if re.fullmatch(r"[A-Za-z0-9_.:-]{1,90}", name):
        return '[name="' + name + '"]'
    return None


def case_templates(page):
    url = page["url"]
    cases = [{
        "title": "Page loads: " + (page.get("title") or url)[:100],
        "page_url": url, "feature": "Navigation and availability",
        "steps": [{"action": "navigate", "url": url}, {"action": "assert_http_status", "max": 399}],
        "expected": "Page responds with HTTP status below 400"
    }]
    headings = [s.strip() for s in page.get("headings", []) if isinstance(s, str) and s.strip()]
    if headings:
        cases.append({
            "title": "Primary heading visible: " + headings[0][:90],
            "page_url": url, "feature": "Content verification",
            "steps": [{"action": "navigate", "url": url},
                      {"action": "assert_text", "text": headings[0][:140]}],
            "expected": "Previously discovered heading is present"
        })
    for ctrl in page.get("controls", [])[:30]:
        selector = safe_selector(ctrl)
        if selector and ctrl.get("tag") in ("input", "select", "textarea"):
            cases.append({
                "title": "Form control visible: " + (ctrl.get("name") or ctrl.get("id") or ctrl.get("testid"))[:80],
                "page_url": url, "feature": "Form accessibility",
                "steps": [{"action": "navigate", "url": url},
                          {"action": "assert_locator_visible", "selector": selector}],
                "expected": "Discovered form control remains visible"
            })
    return cases


def generate_cases(discovery_id, selected_urls=None, selected_features=None):
    discovery = db.one("SELECT * FROM discoveries WHERE id=?", (discovery_id,))
    if not discovery or discovery["status"] != "completed":
        raise ValueError("A completed discovery is required")
    created = []
    selected_urls = set(selected_urls) if selected_urls is not None else None
    selected_features = set(selected_features) if selected_features is not None else None
    for page in db.loads(discovery["pages_json"], []):
        if page.get("discovery_error") or (selected_urls is not None and page.get("url") not in selected_urls):
            continue
        for case in case_templates(page):
            if selected_features is not None and case["feature"] not in selected_features:
                continue
            exists = db.one(
                "SELECT id FROM test_cases WHERE application_id=? AND page_url=? AND title=?",
                (discovery["application_id"], case["page_url"], case["title"])
            )
            if exists:
                continue
            cid = db.ident()
            db.insert("test_cases", {
                "id": cid, "application_id": discovery["application_id"],
                "discovery_id": discovery_id, "page_url": case["page_url"],
                "title": case["title"], "feature": case["feature"],
                "steps_json": db.dumps(case["steps"]), "expected": case["expected"],
                "status": "draft", "created_at": db.now()
            })
            created.append(cid)
    return created


def validate_steps(steps, app_root):
    if not isinstance(steps, list) or not (1 <= len(steps) <= 60):
        raise ValueError("Steps must be a list of 1 to 60 actions")
    for step in steps:
        if not isinstance(step, dict) or step.get("action") not in VALID_ACTIONS:
            raise ValueError("Unsupported step action")
        if step["action"] == "navigate" and not normalized(step.get("url", ""), app_root):
            raise ValueError("Navigation must remain on the application's origin")
        if step["action"] in ("click", "fill", "assert_locator_visible", "assert_value", "assert_attribute"):
            selector = step.get("selector", "")
            if not isinstance(selector, str) or not 1 <= len(selector) <= 250:
                raise ValueError("Selector required, maximum 250 characters")
        if step["action"] == "assert_metric_numeric":
            if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,90}", str(step.get("key", ""))):
                raise ValueError("Metric key must be a safe data-qa-value identifier")
            if not any(k in step for k in ("target", "min", "max")):
                raise ValueError("Numeric metric requires target, min or max")
            for key in ("target", "min", "max", "tolerance"):
                if key in step:
                    try:
                        float(step[key])
                    except (ValueError, TypeError):
                        raise ValueError("Metric limits must be numeric")
        if step["action"] in ("fill", "click") and step.get("allow_destructive"):
            raise ValueError("Destructive actions are not supported")


def run_case(page, case, app_root, capture_dir):
    steps = db.loads(case["steps_json"], [])
    validate_steps(steps, app_root)
    outputs = []
    last_response = None
    for step in steps:
        action = step["action"]
        if action == "navigate":
            url = normalized(step["url"], app_root)
            if not url:
                raise AssertionError("Navigation outside application is blocked")
            last_response = page.goto(url, wait_until="domcontentloaded", timeout=22000)
            outputs.append({"action": action, "url": page.url, "http_status": last_response.status if last_response else None})
        elif action == "assert_http_status":
            assert last_response is not None, "No response available"
            assert last_response.status <= int(step.get("max", 399)), "Unexpected HTTP status: " + str(last_response.status)
            outputs.append({"action": action, "http_status": last_response.status})
        elif action == "assert_title_contains":
            value = page.title()
            assert step.get("text", "") in value, "Title mismatch"
            outputs.append({"action": action, "actual": value})
        elif action == "assert_text":
            text = step.get("text", "")
            assert text and page.get_by_text(text, exact=False).count() > 0, "Expected text not found"
            outputs.append({"action": action, "matched": True})
        elif action == "assert_locator_visible":
            visible = page.locator(step["selector"]).first.is_visible(timeout=5000)
            assert visible, "Control not visible"
            outputs.append({"action": action, "visible": visible})
        elif action == "assert_url_contains":
            assert step.get("text", "") in page.url, "URL mismatch"
            outputs.append({"action": action, "url": page.url})
        elif action == "fill":
            page.locator(step["selector"]).first.fill(str(step.get("value", "")), timeout=8000)
            outputs.append({"action": action, "filled": True, "value": "[redacted]"})
        elif action == "click":
            page.locator(step["selector"]).first.click(timeout=8000)
            outputs.append({"action": action, "clicked": True})
        elif action == "assert_metric_numeric":
            selector = '[data-qa-value="' + step["key"] + '"]'
            raw = page.locator(selector).first.inner_text(timeout=5000).strip()
            numeric = re.search(r"-?[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?", raw)
            assert numeric, "Metric is not numeric: " + step["key"]
            actual = float(numeric.group(0).replace(",", ""))
            if "min" in step:
                assert actual >= float(step["min"]), "Metric below approved minimum"
            if "max" in step:
                assert actual <= float(step["max"]), "Metric above approved maximum"
            if "target" in step:
                assert abs(actual - float(step["target"])) <= float(step.get("tolerance", 0)), "Metric outside tolerance"
            outputs.append({"action": action, "key": step["key"], "actual": actual})
        elif action == "assert_value":
            actual = page.locator(step["selector"]).first.input_value(timeout=5000)
            assert actual == str(step.get("value", "")), "Input value mismatch"
            outputs.append({"action": action, "matched": True})
        elif action == "assert_attribute":
            actual = page.locator(step["selector"]).first.get_attribute(str(step.get("name", "")))
            assert actual == step.get("value"), "Attribute mismatch"
            outputs.append({"action": action, "matched": True})
    metrics = {
        x["key"]: x["value"] for x in page.locator("[data-qa-value]").evaluate_all(
            "(ns) => ns.slice(0,100).map(n=>({key:n.getAttribute('data-qa-value'),value:(n.textContent||'').trim().slice(0,250)}))"
        ) if x["key"]
    }
    return {"steps": outputs, "title": page.title(), "final_url": page.url, "metrics": metrics}


def _previous_run(application_id, started_at, exclude_id):
    return db.one(
        "SELECT * FROM runs WHERE application_id=? AND id<>? "
        "AND status='completed' AND started_at<=? ORDER BY started_at DESC LIMIT 1",
        (application_id, exclude_id, started_at)
    )


def screenshot_difference(old_path, new_path):
    """Fraction of changed pixels; review-only, not an assertion failure."""
    try:
        from PIL import Image, ImageChops
        with Image.open(old_path) as old_src, Image.open(new_path) as new_src:
            old, new = old_src.convert("RGB"), new_src.convert("RGB")
            if old.size != new.size:
                return {"changed_fraction": 1.0, "size_changed": True}
            gray = ImageChops.difference(old, new).convert("L")
            gray = gray.point(lambda pixel: 255 if pixel > 20 else 0)
            hist = gray.histogram()
            total = max(1, old.width * old.height)
            changed = sum(hist[1:]) / total
            return {"changed_fraction": round(changed, 5), "size_changed": False}
    except Exception:
        return None


def compare_runs(current, previous):
    if not previous:
        return {"previous_run_id": None, "cases": [], "changed_metrics": [], "duration_changes": [], "visual_changes": [], "message": "First execution; no previous run"}
    old = {r["case_id"]: r for r in db.many("SELECT * FROM case_results WHERE run_id=?", (previous["id"],))}
    new = db.many("SELECT * FROM case_results WHERE run_id=?", (current["id"],))
    transitions, changed, durations, visuals = [], [], [], []
    for row in new:
        before = old.get(row["case_id"])
        previous_status = before["status"] if before else "not_run"
        transition = (
            "new" if not before else "fixed" if before["status"] == "failed" and row["status"] == "passed"
            else "regressed" if before["status"] == "passed" and row["status"] == "failed"
            else "persistent_failure" if row["status"] == "failed"
            else "unchanged"
        )
        transitions.append({"case_id": row["case_id"], "from": previous_status,
                            "to": row["status"], "change": transition})
        prior_metrics = db.loads(before["actual_json"], {}).get("metrics", {}) if before else {}
        latest_metrics = db.loads(row["actual_json"], {}).get("metrics", {})
        if before and before["duration_ms"] > 0:
            delta = row["duration_ms"] - before["duration_ms"]
            percent = round(delta * 100 / before["duration_ms"], 1)
            if abs(percent) >= 20 and abs(delta) >= 100:
                durations.append({"case_id": row["case_id"], "previous_ms": before["duration_ms"],
                                  "current_ms": row["duration_ms"], "delta_pct": percent,
                                  "classification": "slower" if delta > 0 else "faster"})
        if before:
            old_evidence = db.loads(before["evidence_json"], {})
            new_evidence = db.loads(row["evidence_json"], {})
            old_screen, new_screen = old_evidence.get("screenshot"), new_evidence.get("screenshot")
            if old_screen and new_screen:
                previous_path = EVIDENCE / previous["id"] / old_screen
                current_path = EVIDENCE / current["id"] / new_screen
                if previous_path.is_file() and current_path.is_file():
                    difference = screenshot_difference(previous_path, current_path)
                    if difference and difference["changed_fraction"] > 0.01:
                        visuals.append({"case_id": row["case_id"], **difference,
                                        "classification": "visual_change_requires_review"})
        for key in sorted(set(prior_metrics) & set(latest_metrics)):
            if prior_metrics[key] != latest_metrics[key]:
                changed.append({"case_id": row["case_id"], "metric": key,
                                "previous": prior_metrics[key], "current": latest_metrics[key],
                                "classification": "changed_value_requires_review"})
    return {"previous_run_id": previous["id"], "cases": transitions, "changed_metrics": changed,
            "duration_changes": durations, "visual_changes": visuals,
            "message": "Visual, performance and value differences require review; only explicit assertions fail cases"}


def sync_defects(run, results):
    for row in results:
        case = db.one("SELECT title FROM test_cases WHERE id=?", (row["case_id"],))
        fingerprint = hashlib.sha256(row["case_id"].encode()).hexdigest()[:24]
        record = db.one("SELECT * FROM defects WHERE application_id=? AND fingerprint=?",
                        (run["application_id"], fingerprint))
        if row["status"] == "failed":
            detail = db.loads(row["actual_json"], {})
            if record:
                new_state = "reopened" if record["state"] == "fixed" else record["state"]
                db.execute("UPDATE defects SET state=?,last_seen=?,run_id=?,details_json=? WHERE id=?",
                           (new_state, db.now(), run["id"], db.dumps(detail), record["id"]))
            else:
                db.insert("defects", {
                    "id": db.ident(), "application_id": run["application_id"], "fingerprint": fingerprint,
                    "title": case["title"] if case else "Test failure", "severity": "high",
                    "state": "open", "first_seen": db.now(), "last_seen": db.now(),
                    "run_id": run["id"], "details_json": db.dumps(detail)
                })
        elif record and record["state"] in ("open", "reopened"):
            db.execute("UPDATE defects SET state='fixed',last_seen=?,run_id=? WHERE id=?",
                       (db.now(), run["id"], record["id"]))


def execute_run(run_id, selected_case_ids=None):
    run = db.one("SELECT * FROM runs WHERE id=?", (run_id,))
    app = db.one("SELECT * FROM applications WHERE id=?", (run["application_id"],))
    root = validate_url(app["base_url"])
    cases = db.many("SELECT * FROM test_cases WHERE application_id=? AND status='approved' ORDER BY created_at",
                    (app["id"],))
    if selected_case_ids is not None:
        wanted = set(selected_case_ids)
        cases = [c for c in cases if c["id"] in wanted]
    if not cases:
        db.execute("UPDATE runs SET status='failed',finished_at=?,error=? WHERE id=?",
                   (db.now(), "No approved test cases in selected scope", run_id))
        return
    db.execute("UPDATE runs SET status='running' WHERE id=?", (run_id,))
    out_dir = EVIDENCE / run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    try:
        with _browser()() as playwright:
            browser = playwright.chromium.launch(
                headless=os.environ.get("QA_BROWSER_HEADLESS", "true").lower() != "false"
            )
            for index, case in enumerate(cases):
                started = time.monotonic()
                context = browser.new_context(service_workers="block", viewport={"width": 1366, "height": 900})
                context.route("**/*", lambda route: block_external(route, root))
                context.tracing.start(screenshots=True, snapshots=True, sources=False)
                page = context.new_page()
                console_errors, network_errors = [], []
                page.on("console", lambda msg: console_errors.append(msg.text[:300]) if msg.type == "error" else None)
                page.on("pageerror", lambda error: console_errors.append(str(error)[:300]))
                page.on("requestfailed", lambda request: network_errors.append(request.url[:250]))
                actual = {}
                status = "passed"
                filename = re.sub(r"[^A-Za-z0-9_-]", "", case["id"])
                try:
                    actual = run_case(page, case, root, out_dir)
                except Exception as exc:
                    status = "failed"
                    actual["error"] = str(exc)[:1300]
                actual["console_errors"] = console_errors[:40]
                actual["network_errors"] = network_errors[:40]
                screen = filename + ".png"
                trace = filename + ".zip"
                try:
                    page.screenshot(path=str(out_dir / screen), full_page=True, timeout=6000)
                except Exception:
                    screen = None
                try:
                    context.tracing.stop(path=str(out_dir / trace))
                except Exception:
                    trace = None
                context.close()
                duration = int((time.monotonic() - started) * 1000)
                evidence = {"screenshot": screen, "trace": trace}
                record = {"id": db.ident(), "run_id": run_id, "case_id": case["id"],
                          "status": status, "duration_ms": duration,
                          "actual_json": db.dumps(actual), "evidence_json": db.dumps(evidence)}
                db.insert("case_results", record)
                results.append(record)
            browser.close()
        current = db.one("SELECT * FROM runs WHERE id=?", (run_id,))
        previous = _previous_run(app["id"], run["started_at"], run_id)
        comparison = compare_runs(current, previous)
        approved_baseline = db.one(
            "SELECT * FROM runs WHERE application_id=? AND id<>? "
            "AND baseline_id=id AND status='completed' ORDER BY started_at DESC LIMIT 1",
            (app["id"], run_id)
        )
        baseline_comparison = compare_runs(current, approved_baseline)
        passed = sum(x["status"] == "passed" for x in results)
        summary = {"total": len(results), "passed": passed, "failed": len(results) - passed,
                   "comparison": comparison, "approved_baseline_comparison": baseline_comparison}
        db.execute("UPDATE runs SET status='completed',finished_at=?,summary_json=? WHERE id=?",
                   (db.now(), db.dumps(summary), run_id))
        sync_defects(run, results)
        db.audit("system", "run.completed", {"run_id": run_id, "summary": summary})
    except Exception as exc:
        db.execute("UPDATE runs SET status='failed',finished_at=?,error=? WHERE id=?",
                   (db.now(), str(exc)[:1500], run_id))


def schedule_scan(discovery_id, role="anonymous"):
    POOL.submit(discover, discovery_id, role)


def schedule_run(run_id, selected=None):
    POOL.submit(execute_run, run_id, selected)


def due_schedules():
    with SCHEDULE_LOCK:
        rows = db.many("SELECT * FROM schedules WHERE enabled=1 AND next_at<=?", (db.now(),))
        for schedule in rows:
            from datetime import datetime, timedelta, timezone
            next_at = (datetime.now(timezone.utc) +
                       timedelta(minutes=schedule["interval_minutes"])).isoformat(timespec="seconds")
            db.execute("UPDATE schedules SET next_at=? WHERE id=?", (next_at, schedule["id"]))
            run_id = db.ident()
            db.insert("runs", {"id": run_id, "application_id": schedule["application_id"],
                               "build_label": schedule["build_prefix"] + "-" + db.now(),
                               "scope": "approved", "status": "queued",
                               "started_at": db.now(), "summary_json": "{}"})
            schedule_run(run_id)
