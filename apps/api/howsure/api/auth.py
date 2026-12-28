"""The sign-in check that every API route depends on."""

from dataclasses import dataclass
from functools import cache
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import PyJWKClientConnectionError, PyJWTError

from howsure.config import required
from howsure.flows import account


class NotSignedInError(Exception):
    """The token does not prove who is asking."""


class KeyServerError(Exception):
    """The sign-in service's public keys can't be read, so no token can be checked."""


@dataclass(frozen=True)
class SignedIn:
    user_id: UUID
    session_id: UUID


@cache
def _keys() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(required("NEON_AUTH_JWKS_URL"), timeout=5)


def _issuer() -> str:
    url = urlsplit(required("NEON_AUTH_BASE_URL"))
    return f"{url.scheme}://{url.netloc}"


def verified_user_id(token: str, keys: jwt.PyJWKClient, issuer: str) -> UUID:
    try:
        jwt.get_unverified_header(token)
    except PyJWTError as error:
        raise NotSignedInError from error
    try:
        keys.get_jwk_set()
    except (PyJWTError, ValueError, OSError) as error:
        raise KeyServerError from error
    try:
        claims = jwt.decode(
            token,
            keys.get_signing_key_from_jwt(token),
            algorithms=["EdDSA"],
            issuer=issuer,
            audience=issuer,
            leeway=10,  # Seconds that the two servers' clocks may differ.
            options={"require": ["exp", "iss", "aud", "sub"]},
        )
        return UUID(claims["sub"])
    except PyJWKClientConnectionError as error:
        raise KeyServerError from error
    except (PyJWTError, ValueError) as error:
        raise NotSignedInError from error


def not_signed_in() -> HTTPException:
    return HTTPException(401, "You are not signed in.", headers={"WWW-Authenticate": "Bearer"})


def signed_in(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))],
    session_header: Annotated[str | None, Depends(APIKeyHeader(name="X-Sign-In-Session", auto_error=False))],
) -> SignedIn:
    """Answers 401 unless the token is valid and names the owner of a Sign-in Session that still exists."""
    if credentials is None or session_header is None:
        raise not_signed_in()
    try:
        session_id = UUID(session_header)
        user_id = verified_user_id(credentials.credentials, _keys(), _issuer())
    except (ValueError, NotSignedInError) as error:
        raise not_signed_in() from error
    except KeyServerError as error:
        raise HTTPException(503, "Sign-in can't be checked right now. Try again in a minute.") from error
    # The token stays valid for up to 15 minutes after signing out, so the Sign-in Session has the last word.
    if not account.recognise_sign_in_session(user_id, session_id):
        raise not_signed_in()
    return SignedIn(user_id, session_id)
