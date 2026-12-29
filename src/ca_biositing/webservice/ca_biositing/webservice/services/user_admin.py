"""Admin changes to ApiUser rows, with one audit row per changed field."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, text
from sqlmodel import Session, select

from ca_biositing.datamodels.models import ApiUser, ApiUserAudit

_norm = func.lower(func.trim(ApiUser.email))


class UserUpdateConflict(Exception):
    pass


class SelfDisableError(Exception):
    pass


@dataclass
class UserChange:
    user: ApiUser
    email_changed: bool
    disabled_now: bool


def list_users(session: Session, *, limit: int, offset: int, email_missing: bool, email_duplicate: bool):
    stmt = select(ApiUser)
    if email_missing:
        stmt = stmt.where((ApiUser.email.is_(None)) | (func.trim(ApiUser.email) == ""))
    if email_duplicate:
        dups = (
            select(_norm)
            .where(ApiUser.email.is_not(None), func.trim(ApiUser.email) != "")
            .group_by(_norm)
            .having(func.count() > 1)
        )
        stmt = stmt.where(_norm.in_(dups))
    total = session.exec(select(func.count()).select_from(stmt.subquery())).one()
    rows = session.exec(stmt.order_by(ApiUser.id).limit(limit).offset(offset)).all()
    return rows, total


def _audit(session, actor_id, target_id, field, old, new):
    session.add(
        ApiUserAudit(
            actor_id=actor_id, target_id=target_id, field=field,
            old_value=None if old is None else str(old),
            new_value=None if new is None else str(new),
            at=datetime.now(timezone.utc),
        )
    )


def update_user(session: Session, actor: ApiUser, user: ApiUser, changes: dict) -> UserChange:
    """Apply `changes` (keys from AdminUserUpdate.model_fields_set) and commit."""
    # Lock and reload so the audit's old values are the ones actually overwritten.
    session.refresh(user, with_for_update=True)
    email_changed = disabled_now = False
    if "email" in changes and changes["email"] != user.email:
        new_email: Optional[str] = changes["email"]
        if new_email is not None:
            # Serialize concurrent claims on the same email until commit; each request
            # locks only its own row, so without this two could both pass the check.
            # PR 6's unique index will enforce this in the database.
            if session.get_bind().dialect.name == "postgresql":
                session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:email))"), {"email": new_email})
            clash = session.exec(
                select(ApiUser.id).where(_norm == new_email, ApiUser.id != user.id)
            ).first()
            if clash is not None:
                raise UserUpdateConflict("email already used by another user")
        _audit(session, actor.id, user.id, "email", user.email, new_email)
        user.email = new_email
        email_changed = True
    if "full_name" in changes and changes["full_name"] != user.full_name:
        _audit(session, actor.id, user.id, "full_name", user.full_name, changes["full_name"])
        user.full_name = changes["full_name"]
    if changes.get("disabled") is not None and changes["disabled"] != user.disabled:
        if user.id == actor.id and changes["disabled"]:
            raise SelfDisableError("admins cannot disable their own account")
        _audit(session, actor.id, user.id, "disabled", user.disabled, changes["disabled"])
        user.disabled = changes["disabled"]
        disabled_now = user.disabled
    if (email_changed or changes.get("clear_google_sub")) and user.google_sub is not None:
        _audit(session, actor.id, user.id, "google_sub", "set", None)
        user.google_sub = None
    session.add(user)
    session.commit()
    session.refresh(user)
    return UserChange(user=user, email_changed=email_changed, disabled_now=disabled_now)
