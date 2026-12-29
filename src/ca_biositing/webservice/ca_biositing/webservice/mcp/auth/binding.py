"""Bind a verified Google identity to exactly one ApiUser (spec §5 Identity binding)."""

from __future__ import annotations

import enum
import logging
from datetime import datetime, timezone
from typing import Union

from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ca_biositing.datamodels.models import ApiUser, ApiUserAudit

logger = logging.getLogger(__name__)


class BindRefused(enum.Enum):
    NO_ACCOUNT = "no_account"          # zero matches, several matches, or disabled
    ALREADY_LINKED = "already_linked"  # the email's account is linked to another Google sub


def _claim(session: Session, user_id: int, email: str, sub: str) -> bool:
    # Re-check email and disabled too: an admin may have changed either since the match above.
    result = session.execute(
        update(ApiUser)
        .where(
            ApiUser.id == user_id,
            ApiUser.google_sub.is_(None),
            ApiUser.disabled.is_(False),
            func.lower(func.trim(ApiUser.email)) == email,
        )
        .values(google_sub=sub)
    )
    return result.rowcount == 1


def bind_google_identity(session: Session, sub: str, email: str) -> Union[ApiUser, BindRefused]:
    """Return the ApiUser linked to this Google identity, linking it on first sign-in, or why it was refused."""
    linked = session.exec(select(ApiUser).where(ApiUser.google_sub == sub)).first()
    if linked is not None:
        return BindRefused.NO_ACCOUNT if linked.disabled else linked
    matches = session.exec(select(ApiUser).where(func.lower(func.trim(ApiUser.email)) == email)).all()
    if len(matches) != 1:
        logger.info("mcp login refused: %d email matches", len(matches))
        return BindRefused.NO_ACCOUNT
    user = matches[0]
    if user.disabled:
        return BindRefused.NO_ACCOUNT
    if user.google_sub is not None:
        logger.warning("mcp login refused: api_user_id=%s already linked to another Google account", user.id)
        return BindRefused.ALREADY_LINKED
    try:
        claimed = _claim(session, user.id, email, sub)
        if claimed:
            session.add(ApiUserAudit(actor_id=user.id, target_id=user.id, field="google_sub",
                                     old_value=None, new_value="linked", at=datetime.now(timezone.utc)))
        session.commit()
    except IntegrityError:
        session.rollback()
        return BindRefused.ALREADY_LINKED
    session.refresh(user)
    if user.disabled:
        return BindRefused.NO_ACCOUNT
    if not claimed:
        return BindRefused.ALREADY_LINKED
    logger.info("mcp login linked Google account to api_user_id=%s", user.id)
    return user
