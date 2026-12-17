from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_head() -> None:
    # Uptime pingers hit /health with HEAD; it must not 405.
    response = client.head("/health")
    assert response.status_code == 200
