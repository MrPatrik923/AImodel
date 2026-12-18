from uuid import uuid4

import pytest

from app.security.auth import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.security.rbac import has_permission


def test_password_hash_verifies_without_storing_plaintext():
    password = "Strong-test-password-2026!"
    encoded = hash_password(password)

    assert password not in encoded
    assert verify_password(password, encoded)
    assert not verify_password("wrong-password", encoded)


def test_access_token_round_trips_claims_and_rejects_tampering():
    secret = "local-test-signing-secret-with-more-than-32-bytes"
    token = create_access_token(
        user_id=uuid4(), username="operator", role="operator",
        secret=secret, expires_in_seconds=300,
    )

    claims = decode_access_token(token, secret)
    assert claims.username == "operator"
    assert claims.role == "operator"

    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    with pytest.raises(ValueError):
        decode_access_token(tampered, secret)


def test_role_permissions_follow_admin_operator_viewer_policy():
    assert has_permission("admin", "users:write")
    assert has_permission("operator", "cameras:write")
    assert not has_permission("operator", "users:write")
    assert has_permission("viewer", "events:read")
    assert not has_permission("viewer", "lines:write")
    assert not has_permission("unknown", "cameras:read")
