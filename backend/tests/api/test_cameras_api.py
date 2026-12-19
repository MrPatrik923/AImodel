from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.base import Base
from app.db.models import Role, User
from app.db.session import create_database_engine
from app.main import create_app
from app.security.auth import hash_password
from app.workers.manager import CameraRuntimeManager
from app.workers.worker import WorkerSnapshot, WorkerState


def make_client(tmp_path, *, worker_builder=None, runtime_manager=None):
    engine = create_database_engine(f"sqlite:///{tmp_path / 'api-test.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                Role(name="admin", description="Administrator"),
                Role(name="operator", description="Camera and line operator"),
                Role(name="viewer", description="Read-only viewer"),
            ]
        )
        session.flush()
        session.add_all(
            [
                User(username="admin", password_hash=hash_password("Admin-password-123!"), role_name="admin"),
                User(username="operator", password_hash=hash_password("Operator-password-123!"), role_name="operator"),
                User(username="viewer", password_hash=hash_password("Viewer-password-123!"), role_name="viewer"),
            ]
        )
        session.commit()
    settings = Settings(
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'api-test.db'}",
        jwt_secret_key="test-only-signing-key-that-is-at-least-32-bytes",
        secret_encryption_key="MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
    )
    app = create_app(
        settings=settings,
        engine=engine,
        runtime_manager=runtime_manager,
        camera_worker_builder=worker_builder,
    )
    return TestClient(app), engine


def get_token(client, username, password):
    response = client.post(
        "/api/v1/auth/token",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_login_returns_access_token_and_current_user(tmp_path):
    client, engine = make_client(tmp_path)
    token = get_token(client, "operator", "Operator-password-123!")

    response = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert response.json()["username"] == "operator"
    assert response.json()["role"] == "operator"
    client.close()
    engine.dispose()


def test_operator_can_create_camera_but_secrets_are_never_returned(tmp_path):
    client, engine = make_client(tmp_path)
    token = get_token(client, "operator", "Operator-password-123!")
    source_uri = "rtsp://operator:very-secret-password@camera.local:554/live?token=private"

    response = client.post(
        "/api/v1/cameras",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Entrance", "source_uri": source_uri},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["name"] == "Entrance"
    assert payload["source_display"] == "rtsp://camera.local:554/live"
    assert "very-secret-password" not in response.text
    assert "operator@" not in response.text
    assert "private" not in response.text
    assert "source_uri" not in payload
    client.close()
    engine.dispose()


def test_viewer_cannot_create_camera_but_can_list_cameras(tmp_path):
    client, engine = make_client(tmp_path)
    token = get_token(client, "viewer", "Viewer-password-123!")

    create_response = client.post(
        "/api/v1/cameras",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Blocked", "source_uri": "rtsp://camera.local/live"},
    )
    list_response = client.get(
        "/api/v1/cameras", headers={"Authorization": f"Bearer {token}"}
    )

    assert create_response.status_code == 403
    assert list_response.status_code == 200
    assert list_response.json()["items"] == []
    client.close()
    engine.dispose()


def test_invalid_or_unauthorized_requests_are_rejected(tmp_path):
    client, engine = make_client(tmp_path)

    no_token = client.get("/api/v1/cameras")
    token = get_token(client, "operator", "Operator-password-123!")
    invalid_uri = client.post(
        "/api/v1/cameras",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Bad", "source_uri": "https://invalid.local/video"},
    )

    assert no_token.status_code == 401
    assert invalid_uri.status_code == 422
    client.close()
    engine.dispose()


def test_camera_runtime_can_start_check_status_and_stop(tmp_path):
    class FakeWorker:
        def __init__(self, camera_id):
            self.camera_id = str(camera_id)
            self.state = WorkerState.STOPPED

        def start(self):
            if self.state is WorkerState.ONLINE:
                raise RuntimeError("already running")
            self.state = WorkerState.ONLINE

        def stop(self):
            self.state = WorkerState.STOPPED
            return True

        def snapshot(self):
            return WorkerSnapshot(
                camera_id=self.camera_id, state=self.state,
                reconnect_count=0, dropped_frames=0, frames_processed=10,
                fps=5.0, average_latency_ms=2.0, last_error=None,
            )

        def latest_frame(self):
            return None

    workers = []

    def builder(camera_id):
        worker = FakeWorker(camera_id)
        workers.append(worker)
        return worker

    manager = CameraRuntimeManager()
    client, engine = make_client(
        tmp_path, worker_builder=builder, runtime_manager=manager
    )
    token = get_token(client, "operator", "Operator-password-123!")
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/v1/cameras", headers=headers,
        json={"name": "Entrance", "source_uri": "rtsp://camera.local/live"},
    )
    camera_id = created.json()["id"]

    started = client.post(f"/api/v1/cameras/{camera_id}/start", headers=headers)
    status_response = client.get(f"/api/v1/cameras/{camera_id}/status", headers=headers)
    stopped = client.post(f"/api/v1/cameras/{camera_id}/stop", headers=headers)

    assert started.status_code == 200
    assert started.json()["state"] == "online"
    assert status_response.json()["frames_processed"] == 10
    assert stopped.json()["state"] == "stopped"
    client.close()
    engine.dispose()


def test_camera_is_stopped_when_source_is_changed(tmp_path):
    class FakeWorker:
        camera_id = None

        def __init__(self, camera_id):
            self.camera_id = str(camera_id)
            self.stopped = False

        def start(self):
            pass

        def stop(self):
            self.stopped = True

        def snapshot(self):
            return WorkerSnapshot(
                camera_id=self.camera_id, state=WorkerState.STOPPED,
                reconnect_count=0, dropped_frames=0, frames_processed=0,
                fps=0.0, average_latency_ms=0.0, last_error=None,
            )

        def latest_frame(self):
            return None

    workers = []

    def builder(camera_id):
        worker = FakeWorker(camera_id)
        workers.append(worker)
        return worker

    manager = CameraRuntimeManager()
    client, engine = make_client(tmp_path, worker_builder=builder, runtime_manager=manager)
    token = get_token(client, "operator", "Operator-password-123!")
    headers = {"Authorization": f"Bearer {token}"}
    created = client.post(
        "/api/v1/cameras", headers=headers,
        json={"name": "Entrance", "source_uri": "rtsp://camera.local/live"},
    )
    camera_id = created.json()["id"]
    client.post(f"/api/v1/cameras/{camera_id}/start", headers=headers)

    update = client.patch(
        f"/api/v1/cameras/{camera_id}", headers=headers,
        json={"source_uri": "rtsps://camera2.local/live"},
    )

    assert update.status_code == 200
    assert workers[0].stopped
    client.close()
    engine.dispose()
