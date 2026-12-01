"""Add provenance and physical basis metadata columns to residue_factor

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-01

Adds non-breaking, nullable metadata columns (issue #511) to public.residue_factor:
- moisture_content (Numeric)
- processing_share (Numeric)
- collectible_fraction (Numeric)
- is_substream (Boolean, server_default false)
- parent_resource_id (Integer FK -> public.resource.id)
- basis_description (String)
- literature_citation (String)
- citation_doi_or_url (String)
- reference_cultivar_region (String)
- human_verified (Boolean, server_default false)
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0034"
down_revision: Union[str, Sequence[str], None] = "0033"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("residue_factor", sa.Column("moisture_content", sa.Numeric(), nullable=True))
    op.add_column("residue_factor", sa.Column("processing_share", sa.Numeric(), nullable=True))
    op.add_column("residue_factor", sa.Column("collectible_fraction", sa.Numeric(), nullable=True))
    op.add_column(
        "residue_factor",
        sa.Column("is_substream", sa.Boolean(), nullable=True, server_default=sa.text("false")),
    )
    op.add_column("residue_factor", sa.Column("parent_resource_id", sa.Integer(), nullable=True))
    op.add_column("residue_factor", sa.Column("basis_description", sa.String(), nullable=True))
    op.add_column("residue_factor", sa.Column("literature_citation", sa.String(), nullable=True))
    op.add_column("residue_factor", sa.Column("citation_doi_or_url", sa.String(), nullable=True))
    op.add_column(
        "residue_factor", sa.Column("reference_cultivar_region", sa.String(), nullable=True)
    )
    op.add_column(
        "residue_factor",
        sa.Column("human_verified", sa.Boolean(), nullable=True, server_default=sa.text("false")),
    )
    op.create_foreign_key(
        "fk_residue_factor_parent_resource_id_resource",
        "residue_factor",
        "resource",
        ["parent_resource_id"],
        ["id"],
    )
    op.create_check_constraint(
        "ck_residue_factor_moisture_content_range",
        "residue_factor",
        "moisture_content IS NULL OR (moisture_content >= 0 AND moisture_content < 1)",
    )
    op.create_check_constraint(
        "ck_residue_factor_processing_share_range",
        "residue_factor",
        "processing_share IS NULL OR (processing_share > 0 AND processing_share <= 1)",
    )
    op.create_check_constraint(
        "ck_residue_factor_collectible_fraction_range",
        "residue_factor",
        "collectible_fraction IS NULL OR (collectible_fraction >= 0 AND collectible_fraction <= 1)",
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE residue_factor DROP CONSTRAINT IF EXISTS ck_residue_factor_collectible_fraction_range"
    )
    op.execute(
        "ALTER TABLE residue_factor DROP CONSTRAINT IF EXISTS ck_residue_factor_processing_share_range"
    )
    op.execute(
        "ALTER TABLE residue_factor DROP CONSTRAINT IF EXISTS ck_residue_factor_moisture_content_range"
    )
    op.drop_constraint(
        "fk_residue_factor_parent_resource_id_resource",
        "residue_factor",
        type_="foreignkey",
    )
    op.drop_column("residue_factor", "human_verified")
    op.drop_column("residue_factor", "reference_cultivar_region")
    op.drop_column("residue_factor", "citation_doi_or_url")
    op.drop_column("residue_factor", "literature_citation")
    op.drop_column("residue_factor", "basis_description")
    op.drop_column("residue_factor", "parent_resource_id")
    op.drop_column("residue_factor", "is_substream")
    op.drop_column("residue_factor", "collectible_fraction")
    op.drop_column("residue_factor", "processing_share")
    op.drop_column("residue_factor", "moisture_content")
