import json
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import db, engine
from app.main import app


def login(client):
    response = client.post("/api/login", json={
        "username": "admin", "password": "offline-testing-admin-password"
    })
    assert response.status_code == 200, response.text
    return response


def test_health_and_auth_gate():
    with TestClient(app) as client:
        assert client.get("/api/health").json()["mode"] == "offline"
        assert client.get("/api/applications").status_code == 401
        login(client)
        assert client.get("/api/session").json()["role"] == "admin"


def test_application_discovery_approval_and_report():
    with TestClient(app) as client:
        login(client)
        resp = client.post("/api/applications", json={
            "name": "Demo", "base_url": "http://127.0.0.1:8010"
        })
        assert resp.status_code == 200, resp.text
        app_id = resp.json()["id"]
        with patch.object(engine, "schedule_scan"):
            scan = client.post("/api/discoveries", json={
                "application_id": app_id, "role": "anonymous"
            })
        assert scan.status_code == 200
        scan_id = scan.json()["id"]
        db.execute("UPDATE discoveries SET status='completed',pages_json=? WHERE id=?", (
            json.dumps([{"url": "http://127.0.0.1:8010", "title": "Demo",
                         "headings": ["Demo dashboard"], "links": [],
                         "controls": [], "role": "anonymous"}]), scan_id
        ))
        generate = client.post("/api/discoveries/" + scan_id + "/generate")
        assert generate.status_code == 200, generate.text
        assert generate.json()["created_count"] == 2
        case_id = generate.json()["case_ids"][0]
        approve = client.patch("/api/cases/" + case_id, json={"status": "approved"})
        assert approve.status_code == 200
        with patch.object(engine, "schedule_run"):
            run = client.post("/api/runs", json={
                "application_id": app_id, "build_label": "CI-0001", "case_ids": [case_id]
            })
        assert run.status_code == 200, run.text
        run_id = run.json()["id"]
        db.insert("case_results", {
            "id": db.ident(), "run_id": run_id, "case_id": case_id,
            "status": "passed", "duration_ms": 14,
            "actual_json": json.dumps({"steps": [], "metrics": {"orders": "17"}}),
            "evidence_json": "{}"
        })
        db.execute("UPDATE runs SET status='completed',summary_json=? WHERE id=?",
                   (json.dumps({"total": 1, "passed": 1, "failed": 0}), run_id))
        report = client.get("/api/reports/" + run_id)
        assert report.status_code == 200
        assert len(report.json()["results"]) == 1
        for fmt in ("html", "pdf", "xlsx"):
            response = client.get("/api/reports/" + run_id + "/export/" + fmt)
            assert response.status_code == 200, (fmt, response.text[:100])
            assert len(response.content) > 100
        assert client.get("/api/coverage?application_id=" + app_id).json()["discovered_pages"] == 1


def test_rejected_unsafe_case():
    with TestClient(app) as client:
        login(client)
        app_id = client.post("/api/applications", json={
            "name": "Safe scope", "base_url": "http://127.0.0.1:8899"
        }).json()["id"]
        bad = client.post("/api/cases", json={
            "application_id": app_id, "page_url": "http://127.0.0.1:8899",
            "title": "Unsafe", "steps": [{"action": "eval", "code": "alert(1)"}]
        })
        assert bad.status_code == 400
