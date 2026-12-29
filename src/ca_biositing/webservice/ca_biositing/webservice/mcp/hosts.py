from __future__ import annotations

from typing import Iterable, Optional


def host_allowed(host: Optional[str], allowed: Iterable[str]) -> bool:
    """Whether a Host header matches an allowed entry: exact, or `name:*` for any port."""
    if not host:
        return False
    for entry in allowed:
        if host == entry or (entry.endswith(":*") and host.startswith(entry[:-2] + ":")):
            return True
    return False
