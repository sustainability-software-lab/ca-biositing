"""Audit log of admin changes to ApiUser rows."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class ApiUserAudit(SQLModel, table=True):
    """One row per changed field. No FK to api_user, so audit history outlives
    deleted users and test cleanup can delete users without touching it."""

    __tablename__ = "api_user_audit"
    __table_args__ = {"schema": "auth"}

    id: Optional[int] = Field(default=None, primary_key=True)
    actor_id: int = Field(nullable=False, index=True)
    target_id: int = Field(nullable=False, index=True)
    field: str = Field(nullable=False)
    old_value: Optional[str] = Field(default=None)
    new_value: Optional[str] = Field(default=None)
    at: datetime = Field(
        sa_column=sa.Column(
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        )
    )
