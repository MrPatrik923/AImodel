from fastapi.testclient import TestClient

from app.main import create_app


def test_health_endpoint_returns_api_component_status():
    client = TestClient(create_app())

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "components": {"api": "ok"}}


def test_settings_can_be_configured_from_environment(monkeypatch):
    from app.config import Settings

    monkeypatch.setenv("LINECROSSING_APP_NAME", "Test Line Crossing")
    monkeypatch.setenv("LINECROSSING_ENVIRONMENT", "test")

    settings = Settings(_env_file=None)

    assert settings.app_name == "Test Line Crossing"
    assert settings.environment == "test"
