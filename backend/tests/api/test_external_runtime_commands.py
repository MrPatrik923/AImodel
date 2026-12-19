from uuid import UUID

from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

from app.db.models import CameraRuntimeRecord
from tests.api.test_cameras_api import get_token, make_client


def test_production_api_persists_camera_start_stop_commands_for_external_worker(tmp_path):
    client, engine = make_client(tmp_path, runtime_manager=None)
    token = get_token(client, "operator", "Operator-password-123!")
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/v1/cameras",
        headers=headers,
        json={"name": "Entry", "source_uri": "rtsp://camera.local/live"},
    )
    assert created.status_code == 201
    camera_id = created.json()["id"]

    started = client.post(f"/api/v1/cameras/{camera_id}/start", headers=headers)
    assert started.status_code == 200
    assert started.json()["state"] == "connecting"

    with Session(engine) as session:
        runtime = session.get(CameraRuntimeRecord, UUID(camera_id))
        assert runtime is not None
        assert runtime.desired_state == "running"
        assert runtime.restart_required is True

    status = client.get(f"/api/v1/cameras/{camera_id}/status", headers=headers)
    assert status.status_code == 200
    assert status.json()["state"] == "connecting"

    stopped = client.post(f"/api/v1/cameras/{camera_id}/stop", headers=headers)
    assert stopped.status_code == 200
    assert stopped.json()["state"] == "stopping"

    with Session(engine) as session:
        runtime = session.get(CameraRuntimeRecord, camera_id)
        assert runtime is not None
        assert runtime.desired_state == "stopped"
        assert runtime.restart_required is False

    client.close()
    engine.dispose()
