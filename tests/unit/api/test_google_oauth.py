import base64

import httpx
import pytest
from howsure.integrations import google_oauth


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", base64.b64encode(bytes(32)).decode())


def test_a_token_survives_encryption_and_never_looks_the_same_twice():
    first, second = (google_oauth.encrypt_refresh_token("1//refresh-tökén") for _ in range(2))

    assert first != second
    assert b"refresh" not in first
    assert google_oauth.decrypt_refresh_token(first) == "1//refresh-tökén"


@pytest.mark.parametrize("position", [0, 12, -1])
def test_a_changed_token_is_refused(position):
    encrypted = bytearray(google_oauth.encrypt_refresh_token("token"))
    encrypted[position] ^= 1

    with pytest.raises(google_oauth.UnreadableTokenError):
        google_oauth.decrypt_refresh_token(bytes(encrypted))


@pytest.mark.parametrize("encrypted", [b"", b"short", b"not a real token"])
def test_bytes_that_were_never_a_token_are_refused(encrypted):
    with pytest.raises(google_oauth.UnreadableTokenError):
        google_oauth.decrypt_refresh_token(encrypted)


@pytest.mark.parametrize("length", [16, 24, 31, 33])
def test_a_key_that_is_not_32_bytes_is_refused(monkeypatch, length):
    encrypted = google_oauth.encrypt_refresh_token("token")
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", base64.b64encode(bytes(length)).decode())

    with pytest.raises(RuntimeError, match="TOKEN_ENCRYPTION_KEY must be 32 bytes"):
        google_oauth.encrypt_refresh_token("token")
    with pytest.raises(RuntimeError, match="TOKEN_ENCRYPTION_KEY must be 32 bytes"):
        google_oauth.decrypt_refresh_token(encrypted)


@pytest.fixture
def google_answers(monkeypatch):
    monkeypatch.setenv("GOOGLE_REVOKE_URL", "https://google.test/revoke")

    def answer(status: int, body: bytes) -> None:
        monkeypatch.setattr(httpx, "post", lambda *_, **__: httpx.Response(status, content=body))

    return answer


@pytest.mark.parametrize(
    ("status", "body"),
    [(200, b"{}"), (400, b'{"error": "invalid_token", "error_description": "Token expired or revoked"}')],
)
def test_a_token_counts_as_revoked_when_google_revoked_it_or_no_longer_knows_it(google_answers, status, body):
    google_answers(status, body)

    google_oauth.revoke("token")


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (400, b'{"error": "invalid_request"}'),
        (400, b'{"error": {"status": "invalid_token"}}'),
        (400, b'["invalid_token"]'),
        (400, b"<html>invalid_token</html>"),
        (400, b"\xff"),
        (400, b""),
        (401, b'{"error": "invalid_token"}'),
        (503, b""),
    ],
)
def test_any_other_answer_from_google_is_a_failed_revocation(google_answers, status, body):
    google_answers(status, body)

    with pytest.raises(google_oauth.RevokeFailedError):
        google_oauth.revoke("token")
