import base64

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
