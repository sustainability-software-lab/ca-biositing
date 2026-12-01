"""Residue Factor model for biomass resource characterization."""

from decimal import Decimal
from typing import Optional

from sqlmodel import CheckConstraint, Field, Relationship, UniqueConstraint

from ..base import BaseEntity


class ResidueFactor(BaseEntity, table=True):
    """Residue factor data for biomass resources.

    Stores factor values (min/mid/max ranges) and yield data for residue
    characterization. Uses composite unique constraint on (resource_id, factor_type)
    for UPSERT operations.
    """

    __tablename__ = "residue_factor"
    __table_args__ = (
        UniqueConstraint("resource_id", "factor_type", name="uq_residue_factor_resource_id_factor_type"),
        CheckConstraint(
            "moisture_content IS NULL OR (moisture_content >= 0 AND moisture_content < 1)",
            name="ck_residue_factor_moisture_content_range",
        ),
        CheckConstraint(
            "processing_share IS NULL OR (processing_share > 0 AND processing_share <= 1)",
            name="ck_residue_factor_processing_share_range",
        ),
        CheckConstraint(
            "collectible_fraction IS NULL OR (collectible_fraction >= 0 AND collectible_fraction <= 1)",
            name="ck_residue_factor_collectible_fraction_range",
        ),
    )

    # Foreign keys
    resource_id: int = Field(nullable=False, foreign_key="resource.id")
    """Reference to Resource table (required)"""

    resource_name: Optional[str] = Field(default=None)
    """Denormalized resource name for reference (from Resource.name at load time)"""

    data_source_id: Optional[int] = Field(default=None, foreign_key="data_source.id")
    """Reference to DataSource (contains URL and metadata)"""

    # Factor data
    factor_type: Optional[str] = Field(default=None)
    """Type classification of the residue factor"""

    factor_min: Optional[Decimal] = Field(default=None)
    """Minimum factor value"""

    factor_max: Optional[Decimal] = Field(default=None)
    """Maximum factor value"""

    factor_mid: Optional[Decimal] = Field(default=None)
    """Mid-point factor value (calculated if not provided)"""

    # Yield data
    prune_trim_yield: Optional[Decimal] = Field(default=None)
    """Prune/trim yield value"""

    prune_trim_yield_unit_id: Optional[int] = Field(default=None, foreign_key="unit.id")
    """Reference to Unit for prune_trim_yield measurement"""

    # Physical basis, sustainability & provenance metadata (issue #511)
    moisture_content: Optional[Decimal] = Field(default=None)
    """Wet-basis moisture fraction MC_i in [0, 1) (e.g. 0.14 for 14% MC)"""

    processing_share: Optional[Decimal] = Field(default=None)
    """Fraction of harvested commodity entering processing pathway alpha_proc in (0, 1]"""

    collectible_fraction: Optional[Decimal] = Field(default=None)
    """Sustainable/regulatory collectible fraction beta_collect in (0, 1]"""

    is_substream: Optional[bool] = Field(default=False)
    """True for anatomical/processing sub-fractions excluded from additive regional totals"""

    parent_resource_id: Optional[int] = Field(default=None, foreign_key="resource.id")
    """Optional parent Resource FK for substreams (resolved dynamically by name)"""

    basis_description: Optional[str] = Field(default=None)
    """Explicit denominator, moisture, and retention basis description"""

    literature_citation: Optional[str] = Field(default=None)
    """Primary peer-reviewed literature citation"""

    citation_doi_or_url: Optional[str] = Field(default=None)
    """DOI or permanent URL for the literature source"""

    reference_cultivar_region: Optional[str] = Field(default=None)
    """Reference cultivar(s) and California growing region"""

    human_verified: Optional[bool] = Field(default=False)
    """Tracks human domain reviewer sign-off on factor values"""

    # Metadata
    notes: Optional[str] = Field(default=None)
    """Additional notes or comments"""

    # Relationships
    resource: Optional["Resource"] = Relationship(
        sa_relationship_kwargs={"foreign_keys": "[ResidueFactor.resource_id]"}
    )
    parent_resource: Optional["Resource"] = Relationship(
        sa_relationship_kwargs={"foreign_keys": "[ResidueFactor.parent_resource_id]"}
    )
    data_source: Optional["DataSource"] = Relationship()
    prune_trim_yield_unit: Optional["Unit"] = Relationship()
