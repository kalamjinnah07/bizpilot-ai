from fastapi.testclient import TestClient

from app.core.settings import settings
from app.main import app

client = TestClient(app)
expected_health = {"status": "ok", "service": settings.service_name}


def test_root_health() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == expected_health


def test_versioned_health() -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == expected_health
