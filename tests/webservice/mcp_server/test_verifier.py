"""Verifier routing and checks (proposal §2; spec §5 Verifier)."""

from __future__ import annotations

import time
from types import SimpleNamespace

import anyio
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy.exc import OperationalError
from sqlmodel import Session

from ca_biositing.datamodels.models import ApiKey
from ca_biositing.webservice.config import WebServiceConfig
from ca_biositing.webservice.mcp.auth.verifier import McpAuthUnavailable, McpTokenVerifier
from ca_biositing.webservice.services import auth_service
from ca_biositing.webservice.services.auth_service import create_access_token, generate_api_key

AUTHKIT = "https://biocirv.authkit.app"
RESOURCE = "https://mcp.example.org/mcp"
SECRET = "s" * 40
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeJwks:
    def __init__(self, fail=False):
        self.fail = fail

    def get_signing_key_from_jwt(self, token):
        if self.fail:
            raise jwt.PyJWKClientConnectionError("down")
        return SimpleNamespace(key=KEY.public_key())


def _cfg():
    return WebServiceConfig(_env_file=None, deployment_env="local", jwt_secret_key=SECRET,
                            authkit_domain=AUTHKIT, mcp_issuer_url=AUTHKIT, mcp_resource_url=RESOURCE)


def _authkit_token(sub, *, aud=RESOURCE, iss=AUTHKIT, exp_in=300, typ="at+jwt", **extra):
    claims = {"iss": iss, "sub": str(sub), "aud": aud, "exp": int(time.time()) + exp_in,
              "client_id": "client_x", **extra}
    headers = {"kid": "k1", "typ": typ}  # typ=None omits it (PyJWT otherwise adds "JWT")
    return jwt.encode(claims, KEY, algorithm="RS256", headers=headers)


@pytest.fixture
def verifier(session_factory):
    return McpTokenVerifier(_cfg(), session_factory, jwks_client=FakeJwks())


def _verify(v, token):
    return anyio.run(v.verify_token, token)


def test_authkit_token_maps_to_api_user(verifier, make_user):
    u = make_user()
    tok = _verify(verifier, _authkit_token(u.id))
    assert (tok.kind, tok.api_user_id, tok.username, tok.scopes) == ("oauth", u.id, "alice", ["data:read"])
    assert tok.resource == RESOURCE


def test_authkit_token_without_typ_accepted(verifier, make_user):
    assert _verify(verifier, _authkit_token(make_user().id, typ=None)) is not None


@pytest.mark.parametrize(
    "kwargs",
    [
        {"aud": "https://other.example.org/mcp"},
        {"exp_in": -10},
        {"typ": "JWT"},
        {"sub_profile": "ai_agent"},
    ],
)
def test_authkit_token_rejections(verifier, make_user, kwargs):
    assert _verify(verifier, _authkit_token(make_user().id, **kwargs)) is None


@pytest.mark.parametrize("typ", [123, ["at+jwt"], {"a": 1}, True])
def test_authkit_non_string_typ_rejected(verifier, make_user, typ):
    assert _verify(verifier, _authkit_token(make_user().id, typ=typ)) is None


def test_authkit_non_integer_sub_rejected(verifier):
    assert _verify(verifier, _authkit_token("user_01ABC")) is None


def test_authkit_disabled_or_unknown_user_rejected(verifier, make_user):
    assert _verify(verifier, _authkit_token(make_user(disabled=True).id)) is None
    assert _verify(verifier, _authkit_token(99999)) is None


def test_unknown_issuer_rejected(verifier, make_user):
    assert _verify(verifier, _authkit_token(make_user().id, iss="https://evil.example.org")) is None


def test_hs256_token_with_authkit_issuer_rejected(verifier, make_user):
    u = make_user()
    forged = jwt.encode({"iss": AUTHKIT, "sub": str(u.id), "aud": RESOURCE, "exp": int(time.time()) + 300},
                        SECRET, algorithm="HS256")
    assert _verify(verifier, forged) is None


def test_jwks_outage_raises_unavailable(session_factory, make_user):
    v = McpTokenVerifier(_cfg(), session_factory, jwks_client=FakeJwks(fail=True))
    with pytest.raises(McpAuthUnavailable) as info:
        _verify(v, _authkit_token(make_user().id))
    assert info.value.ref


def test_db_outage_raises_unavailable(make_user):
    def broken():
        raise OperationalError("SELECT 1", {}, Exception("down"))

    v = McpTokenVerifier(_cfg(), broken, jwks_client=FakeJwks())
    with pytest.raises(McpAuthUnavailable):
        _verify(v, _authkit_token(1))


def test_api_jwt_accepted_and_portal_or_legacy_rejected(verifier, make_user):
    make_user()
    tok = _verify(verifier, create_access_token({"sub": "alice"}, SECRET, "HS256"))
    assert (tok.kind, tok.username, tok.resource) == ("jwt", "alice", RESOURCE)
    legacy = jwt.encode({"sub": "alice", "exp": int(time.time()) + 60}, SECRET, algorithm="HS256")
    assert _verify(verifier, legacy) is None
    portal = jwt.encode({"sub": "alice", "token_use": "biocirv_portal", "exp": int(time.time()) + 60},
                        SECRET, algorithm="HS256")
    assert _verify(verifier, portal) is None


def test_api_jwt_disabled_user_rejected(verifier, make_user):
    make_user(username="bob", disabled=True)
    assert _verify(verifier, create_access_token({"sub": "bob"}, SECRET, "HS256")) is None


def test_api_key_cached_but_revocation_honoured(verifier, make_user, rw_engine, monkeypatch):
    u = make_user()
    raw, prefix, hashed = generate_api_key()
    with Session(rw_engine) as s:
        key = ApiKey(api_user_id=u.id, name="k", key_prefix=prefix, key_hash=hashed)
        s.add(key)
        s.commit()
        key_id = key.id
    calls = []
    real = auth_service.validate_api_key
    monkeypatch.setattr(
        "ca_biositing.webservice.mcp.auth.verifier.validate_api_key",
        lambda s, k: calls.append(1) or real(s, k),
    )
    assert _verify(verifier, raw).kind == "apikey"
    assert _verify(verifier, raw).api_user_id == u.id
    assert len(calls) == 1
    with Session(rw_engine) as s:
        s.get(ApiKey, key_id).is_active = False
        s.commit()
    assert _verify(verifier, raw) is None


@pytest.mark.parametrize("token", ["", "short", "x" * 129, "a.b"])
def test_malformed_tokens_rejected(verifier, token):
    assert _verify(verifier, token) is None


def _hs256_with_header(header: dict) -> str:
    import base64
    import hashlib
    import hmac
    import json

    def b64(raw: bytes) -> str:
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    signing_input = f"{b64(json.dumps(header).encode())}.{b64(json.dumps({'sub': 'alice'}).encode())}"
    sig = hmac.new(SECRET.encode(), signing_input.encode(), hashlib.sha256).digest()
    return f"{signing_input}.{b64(sig)}"


@pytest.mark.parametrize("header", [{"alg": "HS256", "kid": 123}, {"alg": "HS256", "crit": ["x"]}])
def test_invalid_jwt_headers_rejected_not_raised(verifier, header):
    """PyJWT raises InvalidTokenError (not DecodeError) for these even without signature checks."""
    assert _verify(verifier, _hs256_with_header(header)) is None
