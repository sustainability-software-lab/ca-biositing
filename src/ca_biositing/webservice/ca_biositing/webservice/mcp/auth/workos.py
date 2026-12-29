"""Thin client for the four WorkOS calls PR 1 needs (proposal §2).

Not the workos SDK: workos>=6 needs cryptography>=46, which pydrive2 blocks
(#650). Method names follow the SDK so the swap stays inside this module.
"""

from __future__ import annotations

from typing import Optional

import httpx

API_BASE = "https://api.workos.com"


class WorkOSError(Exception):
    pass


class WorkOSRejected(WorkOSError):
    """4xx: e.g. an invalid or expired external_auth_id."""


class WorkOSUnavailable(WorkOSError):
    """Network error, timeout, or 5xx."""


class WorkOSClient:
    def __init__(self, api_key: str, *, base_url: str = API_BASE, transport=None, timeout: float = 10.0):
        self._http = httpx.Client(base_url=base_url, transport=transport, timeout=timeout,
                                  headers={"Authorization": f"Bearer {api_key}"})

    def _request(self, method: str, path: str, *, ok404: bool = False, **kwargs) -> Optional[httpx.Response]:
        try:
            resp = self._http.request(method, path, **kwargs)
        except httpx.HTTPError as exc:
            raise WorkOSUnavailable(type(exc).__name__) from None
        if ok404 and resp.status_code == 404:
            return None
        if resp.status_code >= 500:
            raise WorkOSUnavailable(f"HTTP {resp.status_code}")
        if resp.status_code >= 400:
            raise WorkOSRejected(f"HTTP {resp.status_code}")
        return resp

    def complete(self, external_auth_id: str, api_user_id: int, email: str) -> str:
        """Complete a pending AuthKit login as this ApiUser and return the URL to redirect the browser to."""
        resp = self._request("POST", "/authkit/oauth2/complete", json={
            "external_auth_id": external_auth_id,
            "user": {"id": str(api_user_id), "email": email},
        })
        return resp.json()["redirect_uri"]

    def _workos_user_id(self, api_user_id: int) -> Optional[str]:
        resp = self._request("GET", f"/user_management/users/external_id/{api_user_id}", ok404=True)
        return None if resp is None else resp.json()["id"]

    def _grants(self, workos_user_id: str) -> list[dict]:
        grants, after = [], None
        while True:
            params = {"limit": 100} | ({"after": after} if after else {})
            body = self._request("GET", f"/user_management/users/{workos_user_id}/authorized_applications",
                                 params=params).json()
            grants.extend(body.get("data", []))
            after = (body.get("list_metadata") or {}).get("after")
            if not after:
                return grants

    def list_grants(self, api_user_id: int) -> list[dict]:
        """Authorized MCP client applications for this ApiUser ([] if WorkOS has no such user)."""
        workos_user_id = self._workos_user_id(api_user_id)
        return [] if workos_user_id is None else self._grants(workos_user_id)

    def revoke_all(self, api_user_id: int) -> int:
        """Revoke every authorized application; uses application.id (revokes all of the
        user's authorizations for that application)."""
        workos_user_id = self._workos_user_id(api_user_id)
        if workos_user_id is None:
            return 0
        app_ids = {g["application"]["id"] for g in self._grants(workos_user_id)}
        for app_id in sorted(app_ids):
            self._request("DELETE", f"/user_management/users/{workos_user_id}/authorized_applications/{app_id}",
                          ok404=True)
        return len(app_ids)
