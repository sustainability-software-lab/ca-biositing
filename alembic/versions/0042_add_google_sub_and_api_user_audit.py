"""Add api_user.google_sub, api_user_audit, normalize emails (#603)

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-17

Emails are trimmed and lowercased so the MCP login can match Google emails
case-insensitively. The normalization is not reversed on downgrade.
biocirv_test_cleanup may DELETE audit rows and SELECT the columns it filters
on; scripts/check_mcp_roles.py keeps a copy of these constants.
"""
from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel
from alembic import op

revision: str = "0042"
down_revision: Union[str, Sequence[str], None] = "0041"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TEST_CLEANUP_ROLE = "biocirv_test_cleanup"
AUDIT_TABLE = "auth.api_user_audit"
AUDIT_CLEANUP_COLUMNS = ("id", "actor_id", "target_id", "at")
# The characters Python's str.isspace() accepts, so the backfill matches
# normalize_email's .strip() (btrim alone strips only spaces).
_WS = r"[\t\n\v\f\r\x1c-\x1f \u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]"
NORMALIZED_EMAIL_SQL = "NULLIF(lower(regexp_replace({col}, '^" + _WS + "+|" + _WS + "+$', '', 'g')), '')"


def upgrade() -> None:
    op.add_column(
        "api_user",
        sa.Column("google_sub", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        schema="auth",
    )
    op.create_index(
        op.f("ix_auth_api_user_google_sub"), "api_user", ["google_sub"], unique=True, schema="auth"
    )
    op.create_table(
        "api_user_audit",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("field", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("old_value", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("new_value", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column(
            "at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
        schema="auth",
    )
    op.create_index(
        op.f("ix_auth_api_user_audit_actor_id"), "api_user_audit", ["actor_id"], schema="auth"
    )
    op.create_index(
        op.f("ix_auth_api_user_audit_target_id"), "api_user_audit", ["target_id"], schema="auth"
    )
    normalized = NORMALIZED_EMAIL_SQL.format(col="email")
    op.execute(f"UPDATE auth.api_user SET email = {normalized} WHERE email IS DISTINCT FROM {normalized}")
    op.execute(f"GRANT DELETE ON {AUDIT_TABLE} TO {TEST_CLEANUP_ROLE}")
    op.execute(
        f"GRANT SELECT ({', '.join(AUDIT_CLEANUP_COLUMNS)}) ON {AUDIT_TABLE} TO {TEST_CLEANUP_ROLE}"
    )


def downgrade() -> None:
    op.execute(
        f"REVOKE SELECT ({', '.join(AUDIT_CLEANUP_COLUMNS)}) ON {AUDIT_TABLE} FROM {TEST_CLEANUP_ROLE}"
    )
    op.execute(f"REVOKE DELETE ON {AUDIT_TABLE} FROM {TEST_CLEANUP_ROLE}")
    op.drop_index(op.f("ix_auth_api_user_audit_target_id"), table_name="api_user_audit", schema="auth")
    op.drop_index(op.f("ix_auth_api_user_audit_actor_id"), table_name="api_user_audit", schema="auth")
    op.drop_table("api_user_audit", schema="auth")
    op.drop_index(op.f("ix_auth_api_user_google_sub"), table_name="api_user", schema="auth")
    op.drop_column("api_user", "google_sub", schema="auth")
