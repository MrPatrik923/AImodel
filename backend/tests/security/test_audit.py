from app.security.audit import redact_sensitive_details


def test_audit_redaction_is_recursive_and_preserves_safe_metadata():
    data = {
        "camera_id": "camera-1",
        "source_uri": "rtsp://user:password@camera.local/live",
        "nested": {
            "authorization": "Bearer token",
            "changed_fields": ["name", "is_active"],
        },
    }

    redacted = redact_sensitive_details(data)

    assert redacted["camera_id"] == "camera-1"
    assert redacted["source_uri"] == "[REDACTED]"
    assert redacted["nested"]["authorization"] == "[REDACTED]"
    assert redacted["nested"]["changed_fields"] == ["name", "is_active"]
