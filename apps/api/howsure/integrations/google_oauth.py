"""Google refresh tokens: encryption at rest, and revoking them at Google."""


def encrypt_refresh_token(token: str) -> bytes:
    raise NotImplementedError


def decrypt_refresh_token(encrypted: bytes) -> str:
    raise NotImplementedError


def revoke(token: str) -> None:
    raise NotImplementedError
