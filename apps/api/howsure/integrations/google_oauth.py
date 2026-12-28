"""Google refresh tokens: encryption at rest, and revoking them at Google."""

import base64
import os

import httpx
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from howsure.config import required

NONCE_BYTES = 12


class UnreadableTokenError(Exception):
    """The stored bytes were changed, or were encrypted with another key."""


class RevokeFailedError(Exception):
    """Google did not confirm the revocation, so it has to be tried again."""


def _cipher() -> AESGCM:
    return AESGCM(base64.b64decode(required("TOKEN_ENCRYPTION_KEY"), validate=True))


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
    # 400 means that the token is already invalid, which is what we want.
    if not response.is_success and response.status_code != 400:
        raise RevokeFailedError(f"Google answered {response.status_code}")
