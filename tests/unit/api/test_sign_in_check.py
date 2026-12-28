import json
import time
from uuid import UUID, uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from howsure.api import auth
from jwt.algorithms import OKPAlgorithm

ORIGIN = "https://sign-in.example"
KEY, OTHER_KEY = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
USER = UUID("6f1f3c1c-6d0c-4c40-9e4b-0d8f2f0f7a10")


class KeyServer(jwt.PyJWKClient):
    """The real client, with the answer of the key server in place of the network."""

    def fetch_data(self):
        return {"keys": [json.loads(OKPAlgorithm.to_jwk(KEY.public_key())) | {"kid": "k1", "alg": "EdDSA"}]}


def token(key=KEY, kid="k1", **claims) -> str:
    usual = {"sub": str(USER), "iss": ORIGIN, "aud": ORIGIN, "exp": int(time.time()) + 900}
    wanted = {name: value for name, value in (usual | claims).items() if value is not None}
    return jwt.encode(wanted, key, algorithm="EdDSA", headers={"kid": kid})


def verified(value: str) -> UUID:
    return auth.verified_user_id(value, KeyServer("https://keys.example"), ORIGIN)


def test_a_good_token_names_its_user():
    assert verified(token()) == USER


@pytest.mark.parametrize(
    "value",
    [
        "",
        "not-a-token",
        token(key=OTHER_KEY),
        token(kid="unknown"),
        token(exp=int(time.time()) - 60),
        token(exp=None),
        token(iss="https://elsewhere.example"),
        token(iss=None),
        token(aud="https://elsewhere.example"),
        token(aud=None),
        token(sub=None),
        token(sub="not-a-uuid"),
        jwt.encode({"sub": str(USER)}, None, algorithm="none", headers={"kid": "k1"}),
        jwt.encode({"sub": str(USER)}, "s" * 32, algorithm="HS256", headers={"kid": "k1"}),
    ],
)
def test_any_other_token_is_refused(value):
    with pytest.raises(auth.NotSignedInError):
        verified(value)


def test_an_unreachable_key_server_is_not_the_users_fault():
    nothing_listens = jwt.PyJWKClient("http://127.0.0.1:1/jwks.json", timeout=1)
    with pytest.raises(auth.KeyServerError):
        auth.verified_user_id(token(), nothing_listens, ORIGIN)


@pytest.fixture
def sign_in_settings(monkeypatch):
    monkeypatch.setenv("NEON_AUTH_BASE_URL", f"{ORIGIN}/neondb/auth")
    monkeypatch.setenv("NEON_AUTH_JWKS_URL", "http://127.0.0.1:1/jwks.json")
    auth._keys.cache_clear()
    yield
    auth._keys.cache_clear()


def bearer(value: str) -> HTTPAuthorizationCredentials:
    return HTTPAuthorizationCredentials(scheme="Bearer", credentials=value)


def test_every_refusal_looks_the_same(sign_in_settings):
    answers = []
    for credentials, session_id in (
        (None, str(uuid4())),
        (bearer(token()), None),
        (bearer(token()), "not-a-uuid"),
        (bearer("not-a-token"), str(uuid4())),
    ):
        with pytest.raises(HTTPException) as refused:
            auth.signed_in(credentials, session_id)
        answers.append((refused.value.status_code, refused.value.detail))
    assert set(answers) == {(401, "You are not signed in.")}


def test_an_unreachable_key_server_answers_503(sign_in_settings):
    with pytest.raises(HTTPException) as refused:
        auth.signed_in(bearer(token()), str(uuid4()))
    assert refused.value.status_code == 503
