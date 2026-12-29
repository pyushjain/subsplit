from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert client.get("/api/health").status_code == 404


def test_health_head() -> None:
    response = client.head("/healthz")
    assert response.status_code == 200
    assert response.content == b""
