"""Canonical 6-part (and legacy 4-part) replicate group key utilities.

Provides 100% behavioral parity with ``analysis.metadata.resource_audit_workbench``
and ``analysis.metadata.resource_insights_engine`` across all 10 Aim 1 & Aim 2
analytical and bioconversion domains.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from analysis.dashboards.constants import (
    ANALYSIS_TABLE_MAP,
    CANONICAL_DOMAIN_LOOKUP,
    CANONICAL_DOMAIN_SLUGS,
    DOMAIN_SLUG_TO_RECORD_TABLE,
    PROXIMATE_COMPONENT_BUCKET_MAP,
)


def proximate_component_bucket(param_name: str | None) -> str | None:
    """Map a parameter name to its canonical Data Portal proximate component bucket."""
    return PROXIMATE_COMPONENT_BUCKET_MAP.get(
        str(param_name or "").strip().lower()
    )


def canonical_domain_slug(analysis_type: str | None) -> str:
    """Normalize an analysis domain display name or slug to its canonical 10-domain slug."""
    cleaned = str(analysis_type or "").strip().lower()
    if not cleaned:
        return "unknown"
    if cleaned.endswith("_record"):
        cleaned = cleaned[: -len("_record")].strip()
    if cleaned in CANONICAL_DOMAIN_LOOKUP:
        return CANONICAL_DOMAIN_LOOKUP[cleaned]
    for slug in CANONICAL_DOMAIN_SLUGS:
        if slug in cleaned:
            return slug
    return cleaned


def group_context_label(
    row_or_domain: Mapping[str, Any] | str | None = None,
    row: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> str:
    """Return the context / method label defining experimental conditions for a replicate group."""
    merged: dict[str, Any] = {}
    if isinstance(row_or_domain, Mapping):
        merged.update(row_or_domain)
    if isinstance(row, Mapping):
        merged.update(row)
    if kwargs:
        merged.update(kwargs)
    if (
        isinstance(row_or_domain, str)
        and row_or_domain.strip()
        and not str(merged.get("analysis_type") or "").strip()
    ):
        merged["analysis_type"] = row_or_domain.strip()

    existing = merged.get("group_context_label")
    if isinstance(existing, str) and existing.strip():
        return existing.strip()
    domain_slug = canonical_domain_slug(
        merged.get("analysis_type") or merged.get("domain")
    )
    if domain_slug == "pretreatment":
        pt = (
            str(merged.get("pt_method") or "").strip()
            or (
                str(merged.get("prep_method") or "").strip()
                if "pt_method" not in merged
                else ""
            )
            or "none"
        )
        eh = str(merged.get("eh_method") or "").strip() or "none"
        return f"{pt} · {eh}" if eh and eh != "none" else pt
    if domain_slug == "fermentation":
        pt = str(merged.get("pt_method") or "").strip()
        st = (
            str(merged.get("strain") or "").strip()
            or (
                str(merged.get("prep_method") or "").strip()
                if "strain" not in merged
                else ""
            )
            or "no-strain"
        )
        th = merged.get("time_h")
        base = f"{pt} · {st}" if pt and pt != "none" else st
        if th is not None and str(th).strip() != "":
            try:
                return f"{base} @ {float(th):g}h"
            except (TypeError, ValueError):
                return f"{base} @ {str(th).strip()}h"
        return base
    if domain_slug == "gasification":
        v = (
            str(merged.get("vessel") or "").strip()
            or str(merged.get("reactor_type") or "").strip()
            or str(merged.get("prep_method") or "").strip()
        )
        if v and v.lower() not in {"none", "n/a", "unassigned"}:
            return v if v.lower().startswith("reactor:") else f"Reactor: {v}"
        return "Reactor: Unassigned"
    return str(merged.get("prep_method") or "").strip() or "unassigned"


def compute_canonical_method_signature(
    row_or_domain: Mapping[str, Any] | str | None = None,
    row: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> str:
    """Return the canonical domain-aware method/context signature for a measurement row."""
    return group_context_label(row_or_domain, row, **kwargs)


def resolve_record_table(analysis_type_or_slug: str | None) -> str:
    """Resolve an analysis domain display name, slug, or record table name to its *_record table."""
    cleaned = str(analysis_type_or_slug or "").strip()
    if cleaned in ANALYSIS_TABLE_MAP:
        return ANALYSIS_TABLE_MAP[cleaned]
    lowered = cleaned.lower()
    if lowered in DOMAIN_SLUG_TO_RECORD_TABLE.values():
        return lowered
    slug = canonical_domain_slug(cleaned)
    if slug in DOMAIN_SLUG_TO_RECORD_TABLE:
        return DOMAIN_SLUG_TO_RECORD_TABLE[slug]
    for label, table_name in ANALYSIS_TABLE_MAP.items():
        prefix = label.split()[0].lower()
        if label.lower() in lowered or prefix in lowered:
            return table_name
    return "proximate_record"


def normalize_replicate_group_key(
    raw_key: str | Mapping[str, Any] | None = None,
    prepared_sample: str | None = None,
    analysis_type: str | None = None,
    parameter: str | None = None,
    prep_method: str | None = None,
    experiment: str | None = None,
    *,
    resource_name: str | None = None,
    parameter_name: str | None = None,
) -> str:
    """Build or normalize a canonical 6-part (or legacy 4-part) replicate_group_key."""
    if isinstance(raw_key, Mapping):
        if (
            isinstance(raw_key.get("replicate_group_key"), str)
            and "::" in raw_key["replicate_group_key"]
            and not raw_key.get("resource_name")
            and not raw_key.get("resource")
        ):
            return normalize_replicate_group_key(raw_key["replicate_group_key"])
        res_s = (
            str(raw_key.get("resource_name") or raw_key.get("resource") or "")
            .strip()
            .lower()
        )
        prep_s = str(raw_key.get("prepared_sample") or "").strip().lower()
        dom_s = canonical_domain_slug(
            raw_key.get("analysis_type") or raw_key.get("domain")
        )
        param_s = (
            str(raw_key.get("parameter") or raw_key.get("parameter_name") or "")
            .strip()
            .lower()
        )
        method_s = str(group_context_label(raw_key) or "").strip().lower()
        exp_s = str(raw_key.get("experiment") or "").strip().lower()
        return f"{res_s}::{prep_s}::{dom_s}::{param_s}::{method_s}::{exp_s}"

    has_component_args = any(
        val is not None
        for val in (
            prepared_sample,
            analysis_type,
            parameter,
            parameter_name,
            prep_method,
            experiment,
            resource_name,
        )
    )
    if isinstance(raw_key, str) and ("::" in raw_key or not has_component_args):
        s = raw_key.strip()
        if not s:
            return ""
        if s.lower().startswith("grp::"):
            s = s[5:].strip()
        parts = [p.strip().lower() for p in s.split("::")]
        if len(parts) >= 3:
            parts[2] = canonical_domain_slug(parts[2])
        if len(parts) == 4:
            return "::".join(parts[:4])
        if len(parts) >= 6:
            return "::".join(parts[:6])
        if len(parts) == 5:
            parts.append("")
            return "::".join(parts)
        return "::".join(parts)

    if raw_key is None and not has_component_args:
        return ""

    res_val = resource_name if resource_name is not None else raw_key
    param_val = parameter if parameter is not None else parameter_name
    res_s = str(res_val or "").strip().lower()
    prep_s = str(prepared_sample or "").strip().lower()
    dom_s = canonical_domain_slug(analysis_type)
    param_s = str(param_val or "").strip().lower()
    method_s = str(prep_method or "").strip().lower()
    exp_s = str(experiment or "").strip().lower()
    return f"{res_s}::{prep_s}::{dom_s}::{param_s}::{method_s}::{exp_s}"


def matches_replicate_group_key(
    key_a: str | None,
    key_b: str | None,
) -> bool:
    """Return True if two replicate group keys match on all 6 slots or via 4-part prefix fallback."""
    na = normalize_replicate_group_key(key_a) if key_a else ""
    nb = normalize_replicate_group_key(key_b) if key_b else ""
    if not na or not nb:
        return False
    if na == nb:
        return True
    pa = na.split("::")
    pb = nb.split("::")
    if (len(pa) == 4 or len(pb) == 4) and len(pa) >= 4 and len(pb) >= 4:
        return "::".join(pa[:4]) == "::".join(pb[:4])
    return False
