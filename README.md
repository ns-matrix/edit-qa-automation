# Edit QA Automation

**Local-first, air-gapped Playwright QA and regression platform.** This repository contains a runnable initial application: a FastAPI backend, SQLite evidence store, deterministic Playwright discovery and test runner, local scheduling, a 25-workflow browser interface, optional loopback-only local LLM suggestions, and unified PDF/XLSX/HTML reports.

> **Release status:** Functional foundation for evaluation, not a certified enterprise production release. The UI exposes the full planned navigation. Some advanced capabilities are intentionally identified as follow-up work below rather than represented as complete.

## Quick start on a development workstation

Requirements: Python **3.11 or newer**, a supported Chromium host OS, access to the application under test, and sufficient local disk space.

```bash
git clone https://github.com/ns-matrix/edit-qa-automation.git
cd edit-qa-automation
python -m venv .venv
source .venv/bin/activate             # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
export QA_ADMIN_PASSWORD="choose-a-long-unique-password"
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** and sign in as `admin` with your chosen password. If you did not set `QA_ADMIN_PASSWORD` before the **first** startup, the service creates a random password in `data/bootstrap-password.txt` with restrictive permissions where supported. This file is not tracked by Git.

For Windows PowerShell use `$env:QA_ADMIN_PASSWORD="..."` and `.venv\Scripts\activate`. Chromium must be installed for discovery/execution; the API and dashboard work without a browser, but test jobs will fail with a clear error.

### Optional Docker evaluation

```bash
docker compose up --build
```

The container listens on loopback port 8000 and persists the database and evidence in a named volume. Dockerfile dependency and Chromium installation happen **at image build time**; an air-gapped production host must instead import an image built and validated beforehand.

### Try it against the bundled demo site

In a second terminal:

```bash
source .venv/bin/activate
python -m examples.demo_site
```

The demo runs at **http://127.0.0.1:8010**. In the dashboard:

1. **Register Application** → name `Demo Site`, URL `http://127.0.0.1:8010`.
2. **Application Discovery** → select `anonymous` → start scan.
3. **Application Map** → confirm `/`, `/orders`, `/customers`, and `/form` were found.
4. **Test Case Generation** → generate draft scenarios.
5. **Test Case Repository** → inspect and approve scenarios. The generation screen also supports selected pages and feature classes.
6. **Live Test Execution** → enter a build label and select approved cases.
7. **Execution Results** → inspect screenshots, console events, trace archives and outcomes.
8. **Regression Comparison** → rerun after modifying the demo application; compare previous/current values and case transitions.
9. **Unified QA Report** → download the HTML, PDF or Excel report.

## Navigation and capabilities

The login screen plus these 24 authenticated screens implement the 25-page navigation plan:

- Overview Dashboard
- Application Registry
- Register Application
- Application Discovery
- Application Map
- Testing Configuration
- Test Case Generation
- Test Case Repository
- Test Case Details
- Live Test Execution
- Execution Results
- Coverage Analysis
- Regression Comparison
- Visual Comparison
- Defect Management
- Defect Details
- Execution History
- Unified QA Report
- Scheduled Testing
- Test Data Management
- Environment Management
- AI & Worker Configuration
- Audit Logs
- System Settings

The platform provides application-scoped discovery, link/heading/form inventory, anonymous and saved role state discovery, generation of **draft** checks, an explicit approval gate, custom validated step DSL, same-origin request restrictions, deterministic browser assertions, screenshots and Playwright traces, build-stamped historical runs, case transition classification, instrumented value-change detection, explicit numeric metric assertions, defect lifecycle tracking, local interval scheduling, account roles, audit events and consolidated reports.

## Browser action DSL

Custom test cases accept an array of JSON steps. **Python/JavaScript snippets are not accepted.**

```json
[
  {"action": "navigate", "url": "http://127.0.0.1:8010/orders"},
  {"action": "assert_http_status", "max": 399},
  {"action": "assert_text", "text": "Current orders"},
  {"action": "assert_locator_visible", "selector": "#filter"},
  {"action": "assert_metric_numeric", "key": "order_total", "min": 1000, "max": 2000}
]
```

Other allowlisted steps: `assert_title_contains`, `assert_url_contains`, `assert_value`, `assert_attribute`, `fill`, and `click`. `fill` inputs are redacted in the recorded step output. Actions execute only after operator approval. Numeric metric assertions read from elements with `data-qa-value="metric_name"`; value changes are *informational* unless a deterministic threshold/expectation fails.

## Regression, baselines and reports

Each execution saves its application, build label, timestamp, selected scope, per-test status, duration, actual values, console failures, screenshot and trace artifacts. Comparison to the previous completed run identifies new, fixed, regressed, persistent and unchanged checks. Operators can mark a completed run as an **approved baseline**; subsequent executions also compare against the latest approved baseline for that application. Metric changes are shown separately so volatile data does not automatically trigger false positives.

Unified reports put expected/actual results, comparisons, coverage, evidence and investigation recommendations together. PDF, Excel and HTML are generated locally from stored evidence.

## Local AI integration

Optional local inference server (for example a compatible llama.cpp endpoint):

```bash
export QA_LOCAL_LLM_URL=http://127.0.0.1:8081
export QA_LOCAL_LLM_MODEL=your-local-model-name
```

The AI & Worker Configuration page requests *plain-language coverage suggestions*. The server permits only **loopback HTTP** for model inference. AI text is never executed as code and does not bypass test approvals. Deterministic draft generation works **without** an LLM. The optional **AI Generate Draft Cases** action in the AI & Worker Configuration page proposes cases from a completed discovery; the API rejects unsupported actions and unknown pages, and all accepted cases remain **Draft** until approved.

## Air-gap deployment

The running application uses local FastAPI, SQLite, local Chromium binaries and optionally a local inference server. It does not fetch CDNs, use remote fonts, call cloud LLM endpoints or send telemetry. Browser requests from the test runner are blocked when outside the registered application's origin.

To prepare an offline artifact on a **connected build host** with the same OS and CPU architecture:

```bash
sh scripts/make-offline-bundle.sh
```

Transfer `offline-qa-bundle.tar.gz` into the isolated network, extract it, run `sh install-offline.sh`, set `PLAYWRIGHT_BROWSERS_PATH` to the extracted browser directory, then start Uvicorn. Ensure operating-system runtime libraries required by Chromium are **preinstalled or bundled separately**. The generated bundle is not yet a turnkey cross-platform offline installer; validate it on a disconnected staging host. See [docs/AIRGAP.md](docs/AIRGAP.md).

## Security considerations

- This repository is **public as currently configured on GitHub**. Do not commit company URLs, storage states, passwords, fixtures, screenshots, traces, databases or internal reports.
- Passwords are salted and hashed using PBKDF2-SHA256; session tokens are stored by hash and supplied via HttpOnly, SameSite=Strict cookies.
- Roles: `viewer` (read), `analyst` (register/discover/draft), `operator` (approve/run/manage defects and schedules), and `admin` (users/audit).
- Default HTTP service binds to **127.0.0.1**. Use TLS reverse proxy, authentication hardening, network ACLs and organization policy before multi-user exposure.
- Role-specific browsing requires a locally managed `data/states/<role>.json` Playwright storage-state file. **Never commit it.**
- Restrict access to authorized **test** applications. Do not target production with destructive/custom click workflows without application-owner approval.
- SQLite is suitable for initial single-node evaluation; high-throughput multi-node operation requires a transactional server database, distributed worker queue and an operations design review.

## Verify

```bash
python -m compileall -q app examples tests
pytest -q
node --check app/static/app.js   # optional, if Node.js is installed
```

Tests cover local auth, application creation, draft generation/approval, report export, origin restrictions and DSL validation. A GitHub Actions workflow is included for syntax and API smoke checks. A real Chromium execution smoke test should additionally be conducted on the chosen deployment OS.

## Known gaps before enterprise production

- Configurable visual thresholds, masks and approved screenshot baselines (the current comparator flags >1% raw pixel change for **review**, without automatically failing a case).
- Full authenticated **workflow** discovery beyond link crawling; role sessions require explicitly supplied local storage state.
- Stronger runtime isolation, OS process limits, browser sandbox policy, secret vault and production-grade credential rotation.
- Dedicated PostgreSQL/Redis/queue topology, multi-worker distribution and enterprise SSO.
- Native point-and-click test case editor, workflow replay across multiple roles and flexible per-environment base URL switching.
- Complete outbound isolation and supply-chain validation at the **host/container network** layer; request interception is an application-level guard, not a firewall.
- Fully self-contained disconnected OS package with signed artifacts and native package-manager dependencies.

Use the repository for hands-on evaluation and to iterate toward a production release; do not interpret the current code as a security certification.

## Layout

```text
app/
  main.py         REST endpoints and scheduler
  db.py           SQLite persistence and audit
  engine.py       Playwright discovery, DSL runner and regression
  reporting.py    Unified HTML, PDF, Excel exports
  security.py     Local authentication and roles
  static/         Browser UI (HTML/CSS/JS; no CDN)
examples/         Sample offline QA target
tests/            Unit and API tests
scripts/          Start and offline bundle scripts
docs/             Air-gap and testing notes
```
