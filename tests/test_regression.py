"""Behavioral checks for saved values, image changes and defect state transitions."""
import json
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app import db, engine
from app.main import app


def row(table, **values):
    if "id" not in values:
        values["id"] = db.ident()
    return db.insert(table, values)


def test_comparison_records_changed_values_timing_and_visuals():
    with TestClient(app):
        application = row("applications", name="Comparator", base_url="http://127.0.0.1:8300",
                          description="", created_at=db.now())
        case = row("test_cases", application_id=application["id"], discovery_id=None,
                   page_url="http://127.0.0.1:8300", title="Metric", feature="Data",
                   steps_json='[{"action":"navigate","url":"http://127.0.0.1:8300"}]',
                   expected="Metric", status="approved", created_at=db.now())
        previous = row("runs", application_id=application["id"], build_label="old",
                       scope="approved", status="completed", started_at=db.now(),
                       summary_json="{}")
        current = row("runs", application_id=application["id"], build_label="new",
                      scope="approved", status="completed", started_at=db.now(),
                      summary_json="{}")
        for run, color, metric, duration in [
            (previous, (220, 10, 10), "20", 500),
            (current, (10, 220, 10), "30", 900)
        ]:
            path = engine.EVIDENCE / run["id"]
            path.mkdir(parents=True, exist_ok=True)
            filename = case["id"] + ".png"
            Image.new("RGB", (60, 60), color).save(path / filename)
            row("case_results", run_id=run["id"], case_id=case["id"], status="passed",
                duration_ms=duration,
                actual_json=json.dumps({"metrics": {"count": metric}}),
                evidence_json=json.dumps({"screenshot": filename}))
        comparison = engine.compare_runs(current, previous)
        assert comparison["changed_metrics"][0]["previous"] == "20"
        assert comparison["changed_metrics"][0]["current"] == "30"
        assert comparison["duration_changes"][0]["classification"] == "slower"
        assert comparison["visual_changes"][0]["changed_fraction"] > 0.5
        assert comparison["cases"][0]["change"] == "unchanged"


def test_failed_defect_persists_then_reopens_only_after_fix():
    with TestClient(app):
        application = row("applications", name="Lifecycle", base_url="http://127.0.0.1:8400",
                          description="", created_at=db.now())
        case = row("test_cases", application_id=application["id"], discovery_id=None,
                   page_url="http://127.0.0.1:8400", title="Important route",
                   feature="Navigation", steps_json="[]", expected="Route loads",
                   status="approved", created_at=db.now())
        run = row("runs", application_id=application["id"], build_label="r1",
                  scope="approved", status="completed", started_at=db.now(), summary_json="{}")
        failure = {"case_id": case["id"], "status": "failed",
                   "actual_json": json.dumps({"error": "HTTP 500"})}
        passing = {**failure, "status": "passed"}
        engine.sync_defects(run, [failure])
        d = db.one("SELECT * FROM defects WHERE application_id=?", (application["id"],))
        assert d["state"] == "open"
        engine.sync_defects(run, [failure])
        assert db.one("SELECT state FROM defects WHERE id=?", (d["id"],))["state"] == "open"
        engine.sync_defects(run, [passing])
        assert db.one("SELECT state FROM defects WHERE id=?", (d["id"],))["state"] == "fixed"
        engine.sync_defects(run, [failure])
        assert db.one("SELECT state FROM defects WHERE id=?", (d["id"],))["state"] == "reopened"
