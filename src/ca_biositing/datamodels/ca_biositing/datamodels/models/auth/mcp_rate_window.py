"""Per-ApiUser fixed-window counter for MCP tools/call (spec §5 Rate limiting)."""

from __future__ import annotations

from datetime import datetime

import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class McpRateWindow(SQLModel, table=True):
    """No FK to api_user: test cleanup deletes users without touching this table first."""

    __tablename__ = "mcp_rate_window"
    __table_args__ = {"schema": "auth"}

    api_user_id: int = Field(
        primary_key=True,
        sa_column_kwargs={"autoincrement": False},
        description="ApiUser.id whose MCP tool calls this window counts",
    )
    window_start: datetime = Field(
        sa_column=sa.Column(sa.DateTime(timezone=True), nullable=False),
        description="Start of the current 60-second window",
    )
    count: int = Field(default=0, nullable=False, description="Tool calls counted in the current window")
