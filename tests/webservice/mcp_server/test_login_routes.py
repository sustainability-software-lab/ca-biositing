"""GET /mcp/login and /mcp/login/google/callback (proposal §2, §3 confused deputy)."""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from ca_biositing.datamodels.database import get_session
from ca_biositing.webservice.config import config
from ca_biositing.webservice.main import app
from ca_biositing.webservice.mcp.auth import routes
from ca_biositing.webservice.mcp.auth.google import GoogleLoginError
from ca_biositing.webservice.mcp.auth.workos import WorkOSRejected

HOST = "mcp.example.org"
AUTHKIT = "https://biocirv.authkit.app"


class FakeGoogle:
    def __init__(self):
        self.identity = ("g-1", "a@example.org")
        self.exchanged = []

    def authorization_url(self, redirect_uri, state, nonce, code_challenge):
        self.last = dict(redirect_uri=redirect_uri, state=state, nonce=nonce, challenge=code_challenge)
        return "https://accounts.google.com/o/oauth2/v2/auth?state=" + state

    def exchange(self, code, code_verifier, redirect_uri):
        self.exchanged.append((code, code_verifier, redirect_uri))
        return "id-token"

    def verify_id_token(self, id_token, nonce):
        if nonce != self.last["nonce"]:
            raise GoogleLoginError("nonce")
        return self.identity


class FakeWorkOS:
    def __init__(self):
        self.completed = []
        self.fail = None

    def complete(self, external_auth_id, api_user_id, email):
        if self.fail:
            raise self.fail
        self.completed.append((external_auth_id, api_user_id, email))
        return f"{AUTHKIT}/oauth2/authorize/continue?x=1"


@pytest.fixture
def env(monkeypatch, session_factory, make_user):
    for k, v in {"mcp_enabled": True, "mcp_resource_url": f"https://{HOST}/mcp",
                 "mcp_allowed_hosts": [HOST], "authkit_domain": AUTHKIT}.items():
        monkeypatch.setattr(config, k, v)
    google, workos = FakeGoogle(), FakeWorkOS()

    def _session():
        with session_factory() as s:
            yield s

    app.dependency_overrides[get_session] = _session
    app.dependency_overrides[routes.get_google] = lambda: google
    app.dependency_overrides[routes.get_workos] = lambda: workos
    user = make_user(email="a@example.org")
    client = TestClient(app, base_url=f"https://{HOST}", follow_redirects=False)
    yield client, google, workos, user
    app.dependency_overrides.clear()


def _start(client, ext="ext_01ABC", **extra):
    return client.get("/mcp/login", params={"external_auth_id": ext, **extra})


def test_full_flow_completes_with_cookie_bound_state(env):
    client, google, workos, user = env
    r = _start(client, login_hint="evil@example.org", target_flow="chatgpt_siwc")
    assert r.status_code == 302 and r.headers["location"].startswith("https://accounts.google.com/")
    assert google.last["redirect_uri"] == f"https://{HOST}/mcp/login/google/callback"
    set_cookie = r.headers["set-cookie"].lower()
    for attr in ("httponly", "secure", "samesite=lax", "path=/mcp/login", "max-age=600"):
        assert attr in set_cookie
    cb = client.get("/mcp/login/google/callback", params={"code": "c1", "state": google.last["state"]})
    assert cb.status_code == 302 and cb.headers["location"].startswith(AUTHKIT + "/")
    assert workos.completed == [("ext_01ABC", user.id, "a@example.org")]
    assert 'mcp_login_state=""' in cb.headers["set-cookie"] or "max-age=0" in cb.headers["set-cookie"].lower()


def test_security_headers_on_login_pages(env):
    client, *_ = env
    r = _start(client)
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in r.headers["content-security-policy"]


def test_callback_uses_external_auth_id_from_cookie_only(env):
    client, google, workos, _ = env
    _start(client, ext="ext_victim")
    client.get("/mcp/login/google/callback",
               params={"code": "c1", "state": google.last["state"], "external_auth_id": "ext_attacker"})
    assert workos.completed[0][0] == "ext_victim"


def test_callback_without_cookie_or_wrong_state_is_refused(env):
    client, google, workos, _ = env
    _start(client)
    bad = client.get("/mcp/login/google/callback", params={"code": "c1", "state": "forged"})
    assert bad.status_code == 400
    client.cookies.clear()
    none = client.get("/mcp/login/google/callback", params={"code": "c1", "state": google.last["state"]})
    assert none.status_code == 400
    assert workos.completed == []


@pytest.mark.parametrize("state", ["é", "\u2603" * 43])
def test_non_ascii_state_is_refused_and_clears_cookie(env, state):
    client, _, workos, _ = env
    _start(client)
    r = client.get("/mcp/login/google/callback", params={"code": "c1", "state": state})
    assert r.status_code == 400
    assert 'mcp_login_state=""' in r.headers["set-cookie"] or "max-age=0" in r.headers["set-cookie"].lower()
    assert workos.completed == []


def test_pkce_verifier_matches_challenge(env):
    from ca_biositing.webservice.mcp.auth.google import pkce_challenge

    client, google, *_ = env
    _start(client)
    client.get("/mcp/login/google/callback", params={"code": "c1", "state": google.last["state"]})
    assert pkce_challenge(google.exchanged[0][1]) == google.last["challenge"]


def test_refusal_and_google_error_pages(env):
    client, google, workos, _ = env
    google.identity = ("g-9", "stranger@example.org")
    _start(client)
    r = client.get("/mcp/login/google/callback", params={"code": "c1", "state": google.last["state"]})
    assert r.status_code == 403 and workos.completed == []
    _start(client)
    r = client.get("/mcp/login/google/callback", params={"error": "access_denied", "state": google.last["state"]})
    assert r.status_code == 400


def test_workos_rejection_page(env):
    client, google, workos, _ = env
    workos.fail = WorkOSRejected("HTTP 400")
    _start(client)
    r = client.get("/mcp/login/google/callback", params={"code": "c1", "state": google.last["state"]})
    assert r.status_code == 400 and "start again" in r.text.lower()


@pytest.mark.parametrize("ext", ["", "a" * 300, "bad value", "x<script>"])
def test_invalid_external_auth_id(env, ext):
    client, *_ = env
    assert _start(client, ext=ext).status_code == 400


def test_wrong_host_and_flag_off(env, monkeypatch):
    client, *_ = env
    assert client.get("/mcp/login", params={"external_auth_id": "e1"}, headers={"host": "evil.example.org"}).status_code == 421
    monkeypatch.setattr(config, "mcp_enabled", False)
    assert _start(client).status_code == 404
    assert client.get("/mcp/login/google/callback").status_code == 404
