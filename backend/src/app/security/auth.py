"""Password hashing and minimal HS256-compatible access tokens."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

PBKDF2_ITERATIONS = 310_000
TOKEN_HEADER = {"alg": "HS256", "typ": "JWT"}
ALLOWED_ROLES = {"admin", "operator", "viewer"}


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str) -> str:
    if not isinstance(password, str) or len(password) < 12:
        raise ValueError("password must contain at least 12 characters")
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${_b64encode(salt)}${_b64encode(derived)}"


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, raw_iterations, raw_salt, raw_digest = password_hash.split("$", 3)
        iterations = int(raw_iterations)
        if algorithm != "pbkdf2_sha256" or not 100_000 <= iterations <= 2_000_000:
            return False
        salt = _b64decode(raw_salt)
        expected = _b64decode(raw_digest)
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    except (AttributeError, TypeError, ValueError, UnicodeEncodeError):
        return False
    return hmac.compare_digest(actual, expected)


@dataclass(frozen=True, slots=True)
class TokenClaims:
    subject: str
    username: str
    role: str
    issued_at: int
    expires_at: int


def create_access_token(
    *,
    user_id: UUID,
    username: str,
    role: str,
    secret: str,
    expires_in_seconds: int,
    now: datetime | None = None,
) -> str:
    if role not in ALLOWED_ROLES:
        raise ValueError("unsupported user role")
    if not username.strip():
        raise ValueError("username cannot be empty")
    if len(secret.encode("utf-8")) < 32:
        raise ValueError("JWT signing secret must contain at least 32 bytes")
    if isinstance(expires_in_seconds, bool) or expires_in_seconds < 60:
        raise ValueError("token lifetime must be at least 60 seconds")
    issued_at = now or datetime.now(UTC)
    if issued_at.tzinfo is None or issued_at.utcoffset() is None:
        raise ValueError("token clock must be timezone-aware")
    iat = int(issued_at.timestamp())
    exp = int((issued_at + timedelta(seconds=expires_in_seconds)).timestamp())
    header = _b64encode(json.dumps(TOKEN_HEADER, separators=(",", ":")).encode("utf-8"))
    payload = _b64encode(
        json.dumps(
            {"sub": str(user_id), "username": username, "role": role, "iat": iat, "exp": exp},
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    signature = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64encode(signature)}"


def decode_access_token(
    token: str, secret: str, *, now: datetime | None = None
) -> TokenClaims:
    if len(secret.encode("utf-8")) < 32:
        raise ValueError("JWT signing secret must contain at least 32 bytes")
    try:
        header_part, payload_part, signature_part = token.split(".")
        signing_input = f"{header_part}.{payload_part}".encode("ascii")
        expected_signature = hmac.new(
            secret.encode("utf-8"), signing_input, hashlib.sha256
        ).digest()
        if not hmac.compare_digest(expected_signature, _b64decode(signature_part)):
            raise ValueError("token signature is invalid")
        header = json.loads(_b64decode(header_part))
        payload = json.loads(_b64decode(payload_part))
        if header != TOKEN_HEADER:
            raise ValueError("unsupported token header")
        subject = str(UUID(payload["sub"]))
        username = payload["username"]
        role = payload["role"]
        issued_at = int(payload["iat"])
        expires_at = int(payload["exp"])
        if not isinstance(username, str) or not username.strip() or role not in ALLOWED_ROLES:
            raise ValueError("token claims are invalid")
    except ValueError:
        raise
    except (KeyError, TypeError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("token is malformed") from exc
    current = now or datetime.now(UTC)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("token clock must be timezone-aware")
    if expires_at <= int(current.timestamp()):
        raise ValueError("token has expired")
    if issued_at > int(current.timestamp()) + 60:
        raise ValueError("token issued-at time is in the future")
    return TokenClaims(subject, username, role, issued_at, expires_at)
