"""Google refresh tokens: encryption at rest, and revoking them at Google."""

import base64
import os

import httpx
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from howsure.config import required

KEY_BYTES = 32
NONCE_BYTES = 12


class UnreadableTokenError(Exception):
    """The stored bytes were changed, or were encrypted with another key."""


class RevokeFailedError(Exception):
    """Google did not confirm the revocation, so it has to be tried again."""


def _cipher() -> AESGCM:
    key = base64.b64decode(required("TOKEN_ENCRYPTION_KEY"), validate=True)
    # AESGCM would also take 16 or 24 bytes, which is weaker encryption than we promise.
    if len(key) != KEY_BYTES:
        raise RuntimeError(f"TOKEN_ENCRYPTION_KEY must be {KEY_BYTES} bytes, in base64")
    return AESGCM(key)


def encrypt_refresh_token(token: str) -> bytes:
    nonce = os.urandom(NONCE_BYTES)
    return nonce + _cipher().encrypt(nonce, token.encode(), None)


def decrypt_refresh_token(encrypted: bytes) -> str:
    cipher = _cipher()
    try:
        return cipher.decrypt(encrypted[:NONCE_BYTES], encrypted[NONCE_BYTES:], None).decode()
    except (InvalidTag, ValueError) as error:
        raise UnreadableTokenError("the stored Google token cannot be decrypted") from error


def revoke(token: str) -> None:
    try:
        response = httpx.post(required("GOOGLE_REVOKE_URL"), data={"token": token}, timeout=5)
    except httpx.HTTPError as error:
        raise RevokeFailedError(f"Google could not be reached: {type(error).__name__}") from error
    if not response.is_success and not _already_invalid(response):
        raise RevokeFailedError(f"Google answered {response.status_code}")


def _already_invalid(response: httpx.Response) -> bool:
    """Google no longer accepts the token, which is what we want. A 400 for any other reason is a failure."""
    if response.status_code != 400:
        return False
    try:
        body = response.json()
    except ValueError:
        return False
    return isinstance(body, dict) and body.get("error") == "invalid_token"
