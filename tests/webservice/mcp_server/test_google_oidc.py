from __future__ import annotations

import time
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from ca_biositing.webservice.mcp.auth.google import GoogleLoginError, GoogleOidc, GoogleUnavailable, pkce_challenge

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
CID = "mcp-client.apps.googleusercontent.com"


class Jwks:
    def get_signing_key_from_jwt(self, token):
        return SimpleNamespace(key=KEY.public_key())


def _id_token(**over):
    claims = {"iss": "https://accounts.google.com", "aud": CID, "sub": "g-123", "email": "A@Example.org",
              "email_verified": True, "nonce": "n1", "iat": int(time.time()), "exp": int(time.time()) + 300}
    claims.update(over)
    return jwt.encode({k: v for k, v in claims.items() if v is not None}, KEY, algorithm="RS256")


def _oidc(handler=lambda r: httpx.Response(200, json={"id_token": "tok"})):
    return GoogleOidc(CID, "secret", transport=httpx.MockTransport(handler), jwks_client=Jwks())


def test_pkce_challenge_rfc7636_vector():
    assert pkce_challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk") == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_authorization_url_has_pkce_state_nonce():
    q = parse_qs(urlsplit(_oidc().authorization_url("https://h/mcp/login/google/callback", "s1", "n1", "c1")).query)
    assert q["code_challenge_method"] == ["S256"] and q["code_challenge"] == ["c1"]
    assert q["state"] == ["s1"] and q["nonce"] == ["n1"] and q["scope"] == ["openid email"]
    assert q["client_id"] == [CID] and q["response_type"] == ["code"]


def test_exchange_sends_code_verifier():
    seen = []
    oidc = _oidc(lambda r: seen.append(parse_qs(r.content.decode())) or httpx.Response(200, json={"id_token": "t"}))
    assert oidc.exchange("code1", "verifier1", "https://h/cb") == "t"
    assert seen[0]["code_verifier"] == ["verifier1"] and seen[0]["grant_type"] == ["authorization_code"]


def test_exchange_errors():
    with pytest.raises(GoogleLoginError):
        _oidc(lambda r: httpx.Response(400, json={"error": "invalid_grant"})).exchange("c", "v", "u")
    with pytest.raises(GoogleUnavailable):
        _oidc(lambda r: httpx.Response(503)).exchange("c", "v", "u")


def test_verify_returns_sub_and_normalized_email():
    assert _oidc().verify_id_token(_id_token(), "n1") == ("g-123", "a@example.org")


@pytest.mark.parametrize(
    "over",
    [
        {"aud": "other-client"},
        {"iss": "https://evil.example.org"},
        {"nonce": "other"},
        {"email_verified": None},
        {"email_verified": "true"},
        {"email_verified": False},
        {"email": None},
        {"exp": int(time.time()) - 10},
    ],
)
def test_verify_rejections(over):
    with pytest.raises(GoogleLoginError):
        _oidc().verify_id_token(_id_token(**over), "n1")
