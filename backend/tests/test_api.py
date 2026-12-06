from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint():
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert "embedding_model" in body


def test_protected_routes_require_auth():
    res = client.get("/api/v1/knowledge-bases")
    assert res.status_code == 401

    res_chat = client.post(
        "/api/v1/chat",
        json={"knowledge_base_id": "11111111-1111-1111-1111-111111111111", "query": "hi"},
    )
    assert res_chat.status_code == 401
