"""Encryption and safe display for camera source addresses."""

from __future__ import annotations

from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken


class CameraSecretCipher:
    def __init__(self, key: str | bytes) -> None:
        raw_key = key.encode("utf-8") if isinstance(key, str) else key
        try:
            self._fernet = Fernet(raw_key)
        except (TypeError, ValueError) as exc:
            raise ValueError("camera encryption key is not a valid Fernet key") from exc

    def encrypt(self, source_uri: str) -> bytes:
        if not isinstance(source_uri, str) or not source_uri.strip():
            raise ValueError("camera source URI cannot be empty")
        mask_source_uri(source_uri)
        return self._fernet.encrypt(source_uri.encode("utf-8"))

    def decrypt(self, ciphertext: bytes) -> str:
        try:
            return self._fernet.decrypt(ciphertext).decode("utf-8")
        except (InvalidToken, UnicodeDecodeError, TypeError) as exc:
            raise ValueError("camera source URI could not be decrypted") from exc


def mask_source_uri(source_uri: str) -> str:
    """Return RTSP URI without credentials, query parameters or fragments."""
    if not isinstance(source_uri, str) or not source_uri.strip():
        raise ValueError("camera source URI cannot be empty")
    try:
        parsed = urlsplit(source_uri.strip())
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError("camera source URI is invalid") from exc
    if parsed.scheme.lower() not in {"rtsp", "rtsps"} or not hostname:
        raise ValueError("camera source URI must be a valid rtsp or rtsps URL")
    if parsed.fragment:
        raise ValueError("camera source URI cannot include a fragment")
    host = f"[{hostname}]" if ":" in hostname and not hostname.startswith("[") else hostname
    port_part = f":{port}" if port is not None else ""
    path = parsed.path or "/"
    return f"{parsed.scheme.lower()}://{host}{port_part}{path}"
