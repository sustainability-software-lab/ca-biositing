"""Per-principal fixed-window limiter for tools/call (spec §5 Rate limiting).

Same technique as services.auth_service.check_and_increment_rate_limit:
SELECT ... FOR UPDATE on one row per api_user_id. initialize and tools/list
never reach this code.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ca_biositing.datamodels.models import McpRateWindow

WINDOW_SECONDS = 60


def consume(session: Session, api_user_id: int, limit: int, now: Optional[datetime] = None,
            _retry: bool = True) -> Optional[int]:
    """Count one call. Return None if allowed, else seconds until the window resets."""
    now = now or datetime.now(timezone.utc)
    row = session.exec(
        select(McpRateWindow).where(McpRateWindow.api_user_id == api_user_id).with_for_update()
    ).first()
    if row is None:
        session.add(McpRateWindow(api_user_id=api_user_id, window_start=now, count=1))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
            if not _retry:
                raise
            return consume(session, api_user_id, limit, now, _retry=False)
        return None
    start = row.window_start if row.window_start.tzinfo else row.window_start.replace(tzinfo=timezone.utc)
    elapsed = (now - start).total_seconds()
    if elapsed >= WINDOW_SECONDS:
        row.window_start, row.count = now, 1
    elif row.count >= limit:
        session.rollback()
        return max(1, math.ceil(WINDOW_SECONDS - elapsed))
    else:
        row.count += 1
    session.add(row)
    session.commit()
    return None
