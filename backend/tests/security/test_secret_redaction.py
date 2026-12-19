from app.security.secrets import CameraSecretCipher, mask_source_uri


def test_camera_uri_encryption_round_trips_secret():
    cipher = CameraSecretCipher("MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=")
    source = "rtsps://operator:very-secret@camera.example:8554/live?token=hidden"

    encrypted = cipher.encrypt(source)

    assert encrypted != source.encode()
    assert cipher.decrypt(encrypted) == source


def test_source_uri_mask_removes_credentials_query_and_fragment():
    source = "rtsp://operator:secret@camera.example:554/live?token=private#fragment"

    masked = mask_source_uri(source)

    assert masked == "rtsp://camera.example:554/live"
    assert "secret" not in masked
    assert "private" not in masked
    assert "operator" not in masked
