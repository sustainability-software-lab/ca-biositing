from __future__ import annotations

from ca_biositing.webservice.mcp.tools import feedstocks
from ca_biositing.webservice.services.availability_service import AvailabilityService


def test_list_geoids_bounds_and_flags_truncation(monkeypatch):
    monkeypatch.setattr(AvailabilityService, "list_geoids", staticmethod(lambda session: ["06001", "06003", "06005"]))
    out = feedstocks.list_geoids(None, limit=2)
    assert out.geoids == ["06001", "06003"] and out.truncated is True
    out = feedstocks.list_geoids(None)
    assert out.geoids == ["06001", "06003", "06005"] and out.truncated is False
