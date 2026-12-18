from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db.models import CrossingEvent
from tests.api.test_cameras_api import get_token, make_client


def create_camera(client, token):
    response = client.post(
        "/api/v1/cameras",
        headers={"Authorization": f"Bearer {token}"},
        json={"name": "Entrance", "source_uri": "rtsp://camera.local/live"},
    )
    assert response.status_code == 201
    return UUID(response.json()["id"])


def test_operator_can_create_and_update_virtual_line(tmp_path):
    client, engine = make_client(tmp_path)
    token = get_token(client, "operator", "Operator-password-123!")
    camera_id = create_camera(client, token)
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        f"/api/v1/cameras/{camera_id}/lines",
        headers=headers,
        json={
            "name": "Door line",
            "start_normalized": [0.1, 0.5],
            "end_normalized": [0.9, 0.5],
            "enabled_directions": ["a_to_b", "b_to_a"],
            "dead_band_px": 4,
            "confirmation_observations": 2,
            "cooldown_seconds": 1,
        },
    )
    assert created.status_code == 201
    line = created.json()
    assert line["start_normalized"] == [0.1, 0.5]
    assert line["enabled_directions"] == ["a_to_b", "b_to_a"]

    updated = client.patch(
        f"/api/v1/cameras/{camera_id}/lines/{line['id']}",
        headers=headers,
        json={"start_normalized": [0.2, 0.4]},
    )
    assert updated.status_code == 200
    assert updated.json()["start_normalized"] == [0.2, 0.4]
    assert updated.json()["end_normalized"] == [0.9, 0.5]
    client.close()
    engine.dispose()


def test_line_validation_rejects_out_of_range_and_degenerate_endpoints(tmp_path):
    client, engine = make_client(tmp_path)
    token = get_token(client, "operator", "Operator-password-123!")
    camera_id = create_camera(client, token)
    headers = {"Authorization": f"Bearer {token}"}
    base_payload = {
        "name": "Bad line",
        "start_normalized": [0.1, 0.5],
        "end_normalized": [0.9, 0.5],
        "enabled_directions": ["a_to_b"],
    }

    outside = {**base_payload, "start_normalized": [-0.1, 0.5]}
    degenerate = {**base_payload, "end_normalized": [0.1, 0.5]}
    first = client.post(
        f"/api/v1/cameras/{camera_id}/lines", headers=headers, json=outside
    )
    second = client.post(
        f"/api/v1/cameras/{camera_id}/lines", headers=headers, json=degenerate
    )

    assert first.status_code == 422
    assert second.status_code == 422
    client.close()
    engine.dispose()


def test_viewer_cannot_modify_virtual_lines(tmp_path):
    client, engine = make_client(tmp_path)
    operator_token = get_token(client, "operator", "Operator-password-123!")
    viewer_token = get_token(client, "viewer", "Viewer-password-123!")
    camera_id = create_camera(client, operator_token)
    created = client.post(
        f"/api/v1/cameras/{camera_id}/lines",
        headers={"Authorization": f"Bearer {operator_token}"},
        json={
            "name": "Door line",
            "start_normalized": [0.1, 0.5],
            "end_normalized": [0.9, 0.5],
            "enabled_directions": ["a_to_b"],
        },
    )
    line_id = created.json()["id"]

    response = client.patch(
        f"/api/v1/cameras/{camera_id}/lines/{line_id}",
        headers={"Authorization": f"Bearer {viewer_token}"},
        json={"name": "Modified"},
    )

    assert response.status_code == 403
    client.close()
    engine.dispose()


def test_event_journal_filters_and_direction_stats(tmp_path):
    client, engine = make_client(tmp_path)
    token = get_token(client, "operator", "Operator-password-123!")
    camera_id = create_camera(client, token)
    line_response = client.post(
        f"/api/v1/cameras/{camera_id}/lines",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "name": "Door line",
            "start_normalized": [0.1, 0.5],
            "end_normalized": [0.9, 0.5],
            "enabled_directions": ["a_to_b", "b_to_a"],
        },
    )
    line_id = UUID(line_response.json()["id"])
    crossed_at = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    with Session(engine) as session:
        for direction, seconds in (("a_to_b", 1), ("b_to_a", 2)):
            timestamp = crossed_at + timedelta(seconds=seconds)
            session.add(
                CrossingEvent(
                    event_id=uuid4(), camera_id=camera_id, line_id=line_id,
                    camera_session_id=uuid4(), track_id=7, direction=direction,
                    crossed_at=timestamp,
                    confirmed_at=timestamp + timedelta(milliseconds=100), confidence=0.9,
                )
            )
        session.commit()

    headers = {"Authorization": f"Bearer {token}"}
    journal = client.get(
        "/api/v1/events", headers=headers,
        params={"camera_id": str(camera_id), "line_id": str(line_id), "direction": "b_to_a"},
    )
    stats = client.get(
        "/api/v1/stats/crossings", headers=headers, params={"camera_id": str(camera_id)}
    )

    assert journal.status_code == 200
    assert journal.json()["total"] == 1
    assert journal.json()["items"][0]["direction"] == "b_to_a"
    assert journal.json()["items"][0]["crossed_at"].startswith("2026-12-18T12:00:02")
    assert stats.json() == {"a_to_b": 1, "b_to_a": 1, "total": 2}
    client.close()
    engine.dispose()
