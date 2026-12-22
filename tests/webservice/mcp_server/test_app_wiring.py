"""End-to-end through the real app (spec §7 Integration "Startup through the real app")."""

from __future__ import annotations

import logging

import anyio
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from ca_biositing.webservice.config import config
from ca_biositing.webservice.main import app
from ca_biositing.webservice.mcp import app as mcp_app
from ca_biositing.webservice.mcp.auth.verifier import McpAuthUnavailable
from ca_biositing.webservice.services.auth_service import create_access_token
from ca_biositing.webservice.services.availability_service import AvailabilityService

HOST = "mcp.example.org"
RESOURCE = f"https://{HOST}/mcp"


@pytest.fixture
def mcp_on(monkeypatch, session_factory, make_user):
    for k, v in {"mcp_enabled": True, "mcp_resource_url": RESOURCE, "mcp_allowed_hosts": [HOST],
                 "mcp_allowed_origins": [], "authkit_domain": "https://biocirv.authkit.app",
                 "mcp_issuer_url": "https://biocirv.authkit.app"}.items():
        monkeypatch.setattr(config, k, v)
    monkeypatch.setattr(mcp_app, "rw_session_factory", session_factory)
    monkeypatch.setattr(mcp_app, "ro_session_factory", session_factory)
    monkeypatch.setattr(AvailabilityService, "list_geoids", staticmethod(lambda s: ["06001", "06077"]))
    make_user()
    return create_access_token({"sub": "alice"}, config.jwt_secret_key, config.jwt_algorithm)


def _run(fn):
    async def go():
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),
                                          base_url=f"https://{HOST}") as hc:
                return await fn(hc)
    return anyio.run(go)


def test_flag_off_everything_404(monkeypatch):
    monkeypatch.setattr(config, "mcp_enabled", False)

    async def probe(hc):
        return [(await hc.request(m, p)).status_code for m, p in [
            ("POST", "/mcp"), ("GET", "/.well-known/oauth-protected-resource/mcp"),
            ("GET", "/mcp/login?external_auth_id=x"), ("GET", "/mcp/login/google/callback")]]

    assert _run(probe) == [404, 404, 404, 404]


def test_unauthenticated_gets_401_with_resource_metadata(mcp_on):
    async def probe(hc):
        r = await hc.post("/mcp", json={})
        prm = await hc.get("/.well-known/oauth-protected-resource/mcp")
        return r, prm

    r, prm = _run(probe)
    assert r.status_code == 401
    assert f'resource_metadata="https://{HOST}/.well-known/oauth-protected-resource/mcp"' in r.headers["www-authenticate"]
    assert prm.json()["resource"] == RESOURCE
    assert prm.json()["authorization_servers"] == ["https://biocirv.authkit.app"]


def test_list_and_call_with_api_jwt(mcp_on):
    async def flow(hc):
        hc.headers["Authorization"] = f"Bearer {mcp_on}"
        async with Client(streamable_http_client(f"https://{HOST}/mcp", http_client=hc)) as c:
            tools = (await c.list_tools()).tools
            result = await c.call_tool("list_geoids", {"limit": 1})
            return tools, result

    tools, result = _run(flow)
    assert "list_geoids" in [t.name for t in tools]
    assert all(t.annotations.read_only_hint is True for t in tools)
    assert all("session" not in t.input_schema["properties"] for t in tools)
    geoids_tool = next(t for t in tools if t.name == "list_geoids")
    assert geoids_tool.output_schema["properties"].keys() >= {"geoids", "truncated"}
    assert result.is_error is False
    assert result.structured_content == {"geoids": ["06001"], "truncated": True}


def test_verifier_outage_returns_503_with_ref(mcp_on, monkeypatch):
    def boom(self, token):
        raise McpAuthUnavailable()

    monkeypatch.setattr("ca_biositing.webservice.mcp.auth.verifier.McpTokenVerifier._verify", boom)

    async def probe(hc):
        return await hc.post("/mcp", json={}, headers={"Authorization": f"Bearer {mcp_on}"})

    r = _run(probe)
    assert r.status_code == 503
    assert r.json()["error"] == "temporarily_unavailable" and len(r.json()["ref"]) == 32


def test_authkit_token_with_non_string_typ_is_401(mcp_on, monkeypatch):
    import time
    from types import SimpleNamespace

    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(jwt.PyJWKClient, "get_signing_key_from_jwt",
                        lambda self, token: SimpleNamespace(key=key.public_key()))
    token = jwt.encode({"iss": "https://biocirv.authkit.app", "sub": "1", "aud": RESOURCE,
                        "exp": int(time.time()) + 60}, key, algorithm="RS256", headers={"kid": "k1", "typ": 123})

    async def probe(hc):
        return await hc.post("/mcp", json={}, headers={"Authorization": f"Bearer {token}"})

    r = _run(probe)
    assert r.status_code == 401
    assert r.json()["error"] == "invalid_token"


def test_host_and_origin_checks(mcp_on):
    async def probe(hc):
        auth = {"Authorization": f"Bearer {mcp_on}"}
        bad_host = await hc.post("/mcp", json={}, headers=auth | {"Host": "biocirv-x.a.run.app"})
        bad_origin = await hc.post("/mcp", json={}, headers=auth | {"Origin": "https://evil.example.org"})
        bad_login_host = await hc.get("/mcp/login?external_auth_id=x", headers={"Host": "biocirv-x.a.run.app"})
        return bad_host.status_code, bad_origin.status_code, bad_login_host.status_code

    host, origin, login = _run(probe)
    assert host == 421 and origin == 403 and login == 421


def test_exact_paths_only_and_rest_unaffected(mcp_on):
    async def probe(hc):
        return ((await hc.post("/mcp/mcp", json={})).status_code,
                (await hc.post("/mcp/", json={})).status_code,
                (await hc.get("/hello")).status_code)

    assert _run(probe) == (404, 404, 200)


def test_lifespan_can_run_twice(mcp_on):
    async def probe(hc):
        return (await hc.post("/mcp", json={})).status_code

    assert _run(probe) == 401
    assert _run(probe) == 401


def test_dev_mode_serves_without_auth(monkeypatch, mcp_on):
    monkeypatch.setattr(config, "dev_mode", True)

    async def flow(hc):
        async with Client(streamable_http_client(f"https://{HOST}/mcp", http_client=hc)) as c:
            return await c.call_tool("list_geoids", {})

    assert _run(flow).structured_content["geoids"] == ["06001", "06077"]


def test_access_log_drops_login_query_strings():
    from ca_biositing.webservice.mcp.app import RedactLoginQuery

    rec = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                            ("1.2.3.4", "GET", "/mcp/login/google/callback?code=SECRET&state=S", "1.1", 302), None)
    RedactLoginQuery().filter(rec)
    assert "SECRET" not in rec.getMessage() and "/mcp/login/google/callback" in rec.getMessage()
    other = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '%s - "%s %s HTTP/%s" %d',
                              ("1.2.3.4", "GET", "/v1/x?a=1", "1.1", 200), None)
    RedactLoginQuery().filter(other)
    assert "/v1/x?a=1" in other.getMessage()
