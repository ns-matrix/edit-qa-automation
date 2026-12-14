"""Selection and review-gated local AI generation tests."""
import json
from unittest.mock import patch
from fastapi.testclient import TestClient
from app import db, engine
from app.main import app


def authorized(client):
    assert client.post("/api/login", json={"username": "admin",
        "password": "offline-testing-admin-password"}).status_code == 200


def setup_discovery(client):
    app_response = client.post("/api/applications", json={
        "name": "Generator", "base_url": "http://127.0.0.1:8800"
    })
    app_id = app_response.json()["id"]
    scan = db.insert("discoveries", {
        "id": db.ident(), "application_id": app_id,
        "status": "completed", "started_at": db.now(),
        "pages_json": json.dumps([
            {"url": "http://127.0.0.1:8800", "title": "Home",
             "headings": ["Dashboard"], "links": [], "controls": [], "metrics": []},
            {"url": "http://127.0.0.1:8800/orders", "title": "Orders",
             "headings": ["Orders"], "links": [], "controls": [], "metrics": []}
        ])
    })
    return app_id, scan["id"]


def test_scope_filters_draft_cases():
    with TestClient(app) as client:
        authorized(client)
        app_id, scan_id = setup_discovery(client)
        response = client.post("/api/discoveries/" + scan_id + "/generate", json={
            "page_urls": ["http://127.0.0.1:8800/orders"],
            "features": ["Content verification"]
        })
        assert response.status_code == 200, response.text
        assert response.json()["created_count"] == 1
        cases = client.get("/api/cases?application_id=" + app_id).json()
        assert len(cases) == 1
        assert cases[0]["status"] == "draft"
        assert cases[0]["page_url"].endswith("/orders")


def test_ai_output_restricted_to_safe_drafts():
    import os
    from unittest.mock import patch
    class Reply:
        def raise_for_status(self): pass
        def json(self):
            return {"choices":[{"message":{"content":json.dumps([
                {"title":"Valid check", "page_url":"http://127.0.0.1:8800",
                 "feature":"AI proposed", "expected":"Route succeeds",
                 "steps":[{"action":"navigate","url":"http://127.0.0.1:8800"},
                          {"action":"assert_http_status","max":399}]},
                {"title":"Unsafe check", "page_url":"http://127.0.0.1:8800",
                 "steps":[{"action":"navigate","url":"http://127.0.0.1:8800"},
                          {"action":"click","selector":"#delete-all"}]}
            ])}}]}
    class FakeClient:
        def __init__(self, *args, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def post(self, *args, **kwargs): return Reply()
    with TestClient(app) as client:
        authorized(client)
        app_id, scan_id = setup_discovery(client)
        with patch.dict(os.environ, {"QA_LOCAL_LLM_URL":"http://127.0.0.1:8081",
                                    "QA_LOCAL_LLM_MODEL":"local-test"}),              patch("app.main.httpx.AsyncClient", FakeClient):
            response = client.post("/api/ai/generate", json={
                "application_id":app_id,"discovery_id":scan_id
            })
        assert response.status_code == 200, response.text
        assert response.json()["created_count"] == 1
        assert response.json()["rejected_count"] == 1
        assert all(c["status"]=="draft" for c in client.get(
            "/api/cases?application_id="+app_id).json())
