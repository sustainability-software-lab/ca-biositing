"""Add auth.mcp_rate_window (#603)

Revision ID: 0043
Revises: 0042
Create Date: 2026-12-17

Only the webservice's read-write role uses this table. biocirv_mcp_ro has no
access to auth (checked by scripts/check_readonly_auth_grants.py).
scripts/check_mcp_roles.py keeps a copy of the cleanup constants.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0043"
down_revision: Union[str, Sequence[str], None] = "0042"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TEST_CLEANUP_ROLE = "biocirv_test_cleanup"
TABLE = "auth.mcp_rate_window"
CLEANUP_COLUMNS = ("api_user_id", "window_start")


def upgrade() -> None:
    """Create auth.mcp_rate_window; let biocirv_test_cleanup delete rows and read its cleanup columns."""
    op.create_table(
        "mcp_rate_window",
        sa.Column("api_user_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("api_user_id"),
        schema="auth",
    )
    op.execute(f"GRANT DELETE ON {TABLE} TO {TEST_CLEANUP_ROLE}")
    op.execute(f"GRANT SELECT ({', '.join(CLEANUP_COLUMNS)}) ON {TABLE} TO {TEST_CLEANUP_ROLE}")


def downgrade() -> None:
    """Revoke the cleanup role's grants and drop auth.mcp_rate_window."""
    op.execute(f"REVOKE SELECT ({', '.join(CLEANUP_COLUMNS)}) ON {TABLE} FROM {TEST_CLEANUP_ROLE}")
    op.execute(f"REVOKE DELETE ON {TABLE} FROM {TEST_CLEANUP_ROLE}")
    op.drop_table("mcp_rate_window", schema="auth")
