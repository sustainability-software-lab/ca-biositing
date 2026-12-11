"""Portal authentication, 2-role RBAC, and two-stage QC Audit Workbench endpoints (`/v1/qc/*`).

All routes under `/v1/qc` use the isolated `biocirv_portal_token` cookie and have zero
coupling to CalBioScape endpoints or `ca_biositing.pipeline`.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from typing import Annotated, Any, Callable
from urllib.parse import urlencode
import urllib.request

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ca_biositing.datamodels.database import get_session
from ca_biositing.datamodels.models.qc.qc_review_decision import QcReviewDecision
from ca_biositing.webservice.config import config
from ca_biositing.webservice.services.gsheet_sync_service import (
    diagnose_gsheet_writeback,
    get_gsheet_custom_writer,
    sync_pending_decisions_batch_to_gsheet,
    sync_single_decision_to_gsheet,
)
from ca_biositing.webservice.services import portal_auth as _portal_auth_service
from ca_biositing.webservice.services.portal_auth import (
    PortalUser,
    authorize_portal_email,
    clear_portal_auth_cookie,
    create_portal_token,
    require_portal_admin,
    require_portal_analyst,
    set_portal_auth_cookie,
    verify_google_id_token,
)
from ca_biositing.webservice.services.qc_ledger_service import (
    GSHEET_SYNC_ELIGIBLE_STATUSES,
    VALID_QC_PASS_STATES,
    append_or_update_seed_csv,
    export_decisions_to_csv_string,
    normalize_analysis_domain,
    record_stage1_decision,
    revert_qc_decision,
    serialize_decision,
)

_ORIG_VERIFY_GOOGLE_ID_TOKEN = verify_google_id_token

router = APIRouter(prefix="/qc", tags=["qc-review"])

SessionDep = Annotated[Session, Depends(get_session)]
AnalystDep = Annotated[PortalUser, Depends(require_portal_analyst)]
AdminDep = Annotated[PortalUser, Depends(require_portal_admin)]

CANONICAL_DOMAIN_SLUGS: dict[str, str] = {
    "proximate analysis": "proximate",
    "proximate": "proximate",
    "proximate_record": "proximate",
    "ultimate analysis": "ultimate",
    "ultimate": "ultimate",
    "ultimate_record": "ultimate",
    "compositional analysis": "compositional",
    "compositional": "compositional",
    "compositional_record": "compositional",
    "calorimetry": "calorimetry",
    "calorimetry analysis": "calorimetry",
    "calorimetry_xrd": "calorimetry",
    "calorimetry_record": "calorimetry",
    "xrd": "xrd",
    "xrd analysis": "xrd",
    "xrd_record": "xrd",
    "icp": "icp",
    "icp-oes / icp-ms": "icp",
    "icp elemental analysis": "icp",
    "icp analysis": "icp",
    "icp_record": "icp",
    "xrf": "xrf",
    "xrf elemental": "xrf",
    "xrf elemental analysis": "xrf",
    "xrf analysis": "xrf",
    "xrf_record": "xrf",
    "ash": "xrf",
    "pretreatment": "pretreatment",
    "pretreatment & hydrolysis": "pretreatment",
    "pretreatment_record": "pretreatment",
    "fermentation": "fermentation",
    "fermentation (bioconversion)": "fermentation",
    "fermentation_record": "fermentation",
    "gasification": "gasification",
    "gasification_record": "gasification",
}


def canonical_domain_slug(analysis_type: str | None) -> str:
    """Map an analysis domain display name or slug to its canonical 10-domain slug."""
    cleaned = str(analysis_type or "").strip().lower()
    if not cleaned:
        return "unknown"
    if cleaned.endswith("_record"):
        cleaned = cleaned[: -len("_record")].strip()
    if cleaned in CANONICAL_DOMAIN_SLUGS:
        return CANONICAL_DOMAIN_SLUGS[cleaned]
    for slug in (
        "proximate",
        "ultimate",
        "compositional",
        "calorimetry",
        "xrd",
        "icp",
        "xrf",
        "pretreatment",
        "fermentation",
        "gasification",
    ):
        if slug in cleaned:
            return slug
    return cleaned


def group_context_label(
    row_or_domain: dict[str, Any] | str | None = None,
    row: dict[str, Any] | None = None,
    **kwargs: Any,
) -> str:
    """Return the context / method label defining experimental conditions for a replicate group."""
    merged: dict[str, Any] = {}
    if isinstance(row_or_domain, dict):
        merged.update(row_or_domain)
    if isinstance(row, dict):
        merged.update(row)
    if kwargs:
        merged.update(kwargs)
    if isinstance(row_or_domain, str) and row_or_domain.strip():
        merged.setdefault("analysis_type", row_or_domain.strip())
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
        vessel = str(merged.get("vessel") or merged.get("reactor_type") or "").strip()
        if vessel and vessel.lower() not in {"none", "n/a", "unassigned"}:
            return (
                vessel
                if vessel.lower().startswith("reactor:")
                else f"Reactor: {vessel}"
            )
        return str(merged.get("prep_method") or "").strip() or "unassigned"
    return str(merged.get("prep_method") or "").strip() or "unassigned"


def compute_canonical_method_signature(
    domain_or_table: dict[str, Any] | str | None = None,
    row: dict[str, Any] | None = None,
    **kwargs: Any,
) -> str:
    """Return canonical domain-aware method/context signature (`group_context_label`)."""
    if isinstance(domain_or_table, dict):
        return group_context_label(domain_or_table, row, **kwargs)
    slug = canonical_domain_slug(domain_or_table)
    return group_context_label(slug, row or {}, **kwargs)


def normalize_replicate_group_key(
    raw_key_or_resource: str | dict[str, Any] | None = None,
    prepared_sample: str | None = None,
    analysis_type: str | None = None,
    parameter: str | None = None,
    prep_method: str | None = None,
    experiment: str | None = None,
    *,
    resource_name: str | None = None,
    parameter_name: str | None = None,
) -> str:
    """Normalize a 4-part or 6-part replicate group key or construct a canonical 6-part key."""
    if isinstance(raw_key_or_resource, dict):
        if (
            isinstance(raw_key_or_resource.get("replicate_group_key"), str)
            and "::" in raw_key_or_resource["replicate_group_key"]
            and not raw_key_or_resource.get("resource_name")
            and not raw_key_or_resource.get("resource")
        ):
            return normalize_replicate_group_key(
                raw_key_or_resource["replicate_group_key"]
            )
        res_s = (
            str(
                raw_key_or_resource.get("resource_name")
                or raw_key_or_resource.get("resource")
                or ""
            )
            .strip()
            .lower()
        )
        prep_s = str(raw_key_or_resource.get("prepared_sample") or "").strip().lower()
        dom_s = canonical_domain_slug(
            raw_key_or_resource.get("analysis_type")
            or raw_key_or_resource.get("domain")
        )
        param_s = (
            str(
                raw_key_or_resource.get("parameter")
                or raw_key_or_resource.get("parameter_name")
                or ""
            )
            .strip()
            .lower()
        )
        method_s = str(group_context_label(raw_key_or_resource) or "").strip().lower()
        exp_s = str(raw_key_or_resource.get("experiment") or "").strip().lower()
        return f"{res_s}::{prep_s}::{dom_s}::{param_s}::{method_s}::{exp_s}"

    if (
        raw_key_or_resource is not None
        and "::" in str(raw_key_or_resource)
        and prepared_sample is None
        and analysis_type is None
        and parameter is None
        and resource_name is None
        and parameter_name is None
    ):
        s = str(raw_key_or_resource).strip()
        if s.lower().startswith("grp::"):
            s = s[5:]
        slots = [part.strip().lower() for part in s.split("::")]
        if len(slots) >= 3:
            slots[2] = canonical_domain_slug(slots[2])
        if len(slots) == 4:
            return "::".join(slots[:4])
        if len(slots) >= 6:
            return "::".join(slots[:6])
        if len(slots) == 5:
            slots.append("")
            return "::".join(slots)
        return "::".join(slots)

    if (
        raw_key_or_resource is not None
        and "|" in str(raw_key_or_resource)
        and "::" not in str(raw_key_or_resource)
        and prepared_sample is None
        and analysis_type is None
        and parameter is None
        and resource_name is None
        and parameter_name is None
    ):
        return str(raw_key_or_resource).strip()

    res_val = (
        resource_name if resource_name is not None else (raw_key_or_resource or "")
    )
    param_val = parameter_name if parameter_name is not None else (parameter or "")
    dom_val = canonical_domain_slug(analysis_type)
    parts = [
        str(res_val or "").strip().lower(),
        str(prepared_sample or "").strip().lower(),
        dom_val,
        str(param_val or "").strip().lower(),
        str(prep_method or "").strip().lower(),
        str(experiment or "").strip().lower(),
    ]
    return "::".join(parts)


def matches_replicate_group_key(key_a: str | None, key_b: str | None) -> bool:
    """Match two replicate_group_key strings with automatic 4-part prefix fallback."""
    if not key_a or not key_b:
        return False
    na = normalize_replicate_group_key(str(key_a))
    nb = normalize_replicate_group_key(str(key_b))
    if not na or not nb:
        return False
    if na == nb:
        return True
    pa = na.split("::")
    pb = nb.split("::")
    if (len(pa) == 4 or len(pb) == 4) and len(pa) >= 4 and len(pb) >= 4:
        return "::".join(pa[:4]) == "::".join(pb[:4])
    return False


class GoogleAuthRequest(BaseModel):
    """Request body for Google OIDC login."""

    id_token: str | None = Field(default=None, description="Google OIDC ID token.")
    credential: str | None = Field(
        default=None,
        description="Google Sign-In credential alias for ID token.",
    )


class DevLoginRequest(BaseModel):
    """Request body for localhost-only developer login."""

    email: str = Field(description="Whitelisted analyst or admin email address.")
    name: str | None = Field(default=None, description="Optional display name.")


class Stage1DecisionRequest(BaseModel):
    """Request body for creating or updating a Stage 1 QC review decision."""

    id: int | None = Field(default=None)
    decision_id: int | None = Field(default=None)
    record_table: str = Field(default="proximate_record")
    record_id: str | None = Field(default=None)
    record_ids: list[str] | None = Field(default=None)
    target_record_ids: list[str] | None = Field(default=None)
    replicate_group_key: str | None = Field(default=None)
    resource_name: str = Field(default="unknown")
    analysis_type: str | None = Field(default=None)
    parameter_name: str | None = Field(default=None)
    flag_type: str = Field(default="analyst_flagged")
    flag_trigger_value: str | None = Field(default=None)
    old_qc_pass: str | None = Field(default=None)
    previous_qc_status: str | None = Field(default=None)
    new_qc_pass: str | None = Field(default=None)
    new_qc_status: str | None = Field(default=None)
    decision_status: str | None = Field(default=None)
    status: str | None = Field(default=None)
    decision_action: str | None = Field(default=None)
    decision: str | None = Field(default=None)
    rationale_chips: list[str] | str | None = Field(default=None)
    rationale_tags: list[str] | str | None = Field(default=None)
    review_note: str = Field(default="")
    audit_note: str | None = Field(default=None)
    assigned_to_email: str | None = Field(default=None)
    scope: str | None = Field(
        default=None,
        description="Optional decision scope: 'group' or 'row'. Defaults to 'group' when multiple record_ids or replicate_group_key are present.",
    )


class RevertDecisionRequest(BaseModel):
    """Request body for `POST /v1/qc/decisions/{id}/revert`."""

    reason: str = Field(default="Reverted to open review queue")
    note: str | None = Field(default=None)
    review_note: str | None = Field(default=None)
    # Retained for backward-compatible client payloads; revert_qc_decision always restores
    # each sibling record's true frozen `old_qc_pass` and sets `decision_status = "open"`.
    revert_to_status: str | None = Field(default=None)
    sync_to_gsheet: bool = Field(
        default=False,
        description="If true and caller is admin and decision was previously synced to Google Sheets, also revert the Google Sheet cell.",
    )
    sync_gsheet: bool | None = Field(default=None)


class TrayWorkbenchItem(BaseModel):
    """Single item or replicate group sent from the Selection & Export Tray to the Audit Workbench."""

    record_table: str = Field(default="proximate_record")
    record_id: str | None = Field(default=None)
    record_ids: list[str] | None = Field(default=None)
    replicate_group_key: str | None = Field(default=None)
    resource_name: str = Field(default="unknown")
    analysis_type: str | None = Field(default=None)
    parameter_name: str | None = Field(default=None)
    flag_type: str = Field(default="analyst_flagged")
    flag_trigger_value: str | None = Field(default=None)
    old_qc_pass: str | None = Field(default=None)
    decision_status: str | None = Field(default=None)
    decision_action: str | None = Field(default=None)
    source_label: str | None = Field(default=None)
    scope: str | None = Field(default=None)
    triage_scope: str | None = Field(default=None)
    rationale_chips: list[str] | str | None = Field(default=None)
    assigned_to_email: str | None = Field(default=None)
    review_note: str = Field(default="")


class TrayToWorkbenchRequest(BaseModel):
    """Request body for `POST /v1/qc/tray-to-workbench`."""

    items: list[TrayWorkbenchItem] | None = Field(default=None)
    record_table: str = Field(default="proximate_record")
    record_id: str | None = Field(default=None)
    record_ids: list[str] | None = Field(default=None)
    replicate_group_key: str | None = Field(default=None)
    resource_name: str = Field(default="unknown")
    analysis_type: str | None = Field(default=None)
    parameter_name: str | None = Field(default=None)
    flag_type: str = Field(default="analyst_flagged")
    flag_trigger_value: str | None = Field(default=None)
    old_qc_pass: str | None = Field(default=None)
    decision_status: str | None = Field(default=None)
    decision_action: str | None = Field(default=None)
    source_label: str | None = Field(default=None)
    scope: str | None = Field(default=None)
    triage_scope: str | None = Field(default=None)
    rationale_chips: list[str] | str | None = Field(default=None)
    assigned_to_email: str | None = Field(default=None)
    review_note: str = Field(default="")


class AssignDecisionRequest(BaseModel):
    """Request body for `PATCH /v1/qc/decisions/{id}/assign`."""

    assigned_to_email: str | None = Field(
        default=None,
        description="Target analyst email, 'me', or None/empty to unassign.",
    )
    record_ids: list[str] | None = Field(
        default=None,
        description="Optional list of sibling record_ids in the replicate group to assign.",
    )
    scope: str | None = Field(
        default="group",
        description="Optional assignment scope ('group' or 'row'). Defaults to 'group'.",
    )


class BatchAssignItem(BaseModel):
    """Single item in a bulk assignment request (`POST /v1/qc/decisions/assign-batch`)."""

    id: int | None = Field(default=None)
    decision_id: int | str | None = Field(default=None)
    record_table: str | None = Field(default=None)
    record_id: str | None = Field(default=None)
    record_ids: list[str] | None = Field(default=None)
    replicate_group_key: str | None = Field(default=None)
    resource_name: str | None = Field(default=None)
    analysis_type: str | None = Field(default=None)
    parameter_name: str | None = Field(default=None)
    flag_type: str | None = Field(default=None)
    flag_trigger_value: str | None = Field(default=None)
    old_qc_pass: str | None = Field(default=None)
    review_note: str | None = Field(default=None)


class BatchAssignRequest(BaseModel):
    """Request body for `POST /v1/qc/decisions/assign-batch`."""

    assigned_to_email: str = Field(
        default="",
        description="Target analyst email address or 'me'.",
    )
    assigned_by_email: str | None = Field(
        default=None,
        description="Optional actor email address performing the batch assignment.",
    )
    review_note: str | None = Field(default=None)
    items: list[BatchAssignItem] = Field(default_factory=list)


class BatchGSheetSyncRequest(BaseModel):
    """Optional request body for `POST /v1/qc/decisions/sync-gsheet-batch`."""

    decision_ids: list[int] | None = Field(default=None)


def _count_assigned_open(session: Session, email: str) -> int:
    clean_email = (email or "").strip().lower()
    if not clean_email:
        return 0
    try:
        rows = list(
            session.exec(
                select(QcReviewDecision).where(
                    QcReviewDecision.record_table != "portal_bug_report",
                    QcReviewDecision.assigned_to_email == clean_email,
                    QcReviewDecision.decision_status.in_(
                        ["open", "in_review", "needs_retest"]
                    ),
                )
            ).all()
        )
        return len(rows)
    except Exception:
        return 0


@router.get("/auth/config")
def get_portal_auth_public_config() -> dict[str, Any]:
    """Return public OIDC configuration (`google_client_id`, `allowed_domains`) for `login.html`."""
    return {
        "status": "ok",
        "google_client_id": (config.google_client_id or "").strip(),
        "allowed_domains": list(config.dashboard_allowed_domains or []),
        "require_dashboard_auth": bool(config.require_dashboard_auth),
    }


@router.post("/auth/google")
def login_with_google_oidc(
    payload: GoogleAuthRequest,
    response: Response,
    session: SessionDep,
) -> dict[str, Any]:
    """Verify a Google OIDC ID token, enforce domain/email allowlist, and set `biocirv_portal_token`."""
    raw_token = (payload.id_token or payload.credential or "").strip()
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Google OIDC id_token.",
        )

    verifier = (
        verify_google_id_token
        if verify_google_id_token is not _ORIG_VERIFY_GOOGLE_ID_TOKEN
        else _portal_auth_service.verify_google_id_token
    )
    claims = verifier(raw_token)
    email = str(claims.get("email") or "").strip().lower()
    name = claims.get("name")
    user = authorize_portal_email(email=email, name=name, auth_mode="google_oidc")
    jwt_token = create_portal_token(user)
    set_portal_auth_cookie(response, jwt_token)
    assigned_open_count = _count_assigned_open(session, user.email)

    return {
        "status": "ok",
        "authenticated": True,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "auth_mode": user.auth_mode,
        "assigned_open_count": assigned_open_count,
        "token": jwt_token,
        "user": {
            "email": user.email,
            "name": user.name,
            "role": user.role,
            "auth_mode": user.auth_mode,
            "assigned_open_count": assigned_open_count,
        },
    }


@router.post("/auth/dev-login")
def login_local_dev(
    payload: DevLoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
) -> dict[str, Any]:
    """Localhost-only developer login that still enforces the portal domain/email allowlist."""
    env_name = os.environ.get("ENV", "development").strip().lower()
    client_host = (request.client.host if request.client else "").strip().lower()
    url_host = (request.url.hostname or "").strip().lower()
    allowed_local_hosts = {"127.0.0.1", "localhost", "::1", "testclient"}

    if env_name == "production" or (
        client_host not in allowed_local_hosts and url_host not in allowed_local_hosts
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Developer login is restricted to localhost in non-production environments.",
        )

    user = authorize_portal_email(
        email=payload.email,
        name=payload.name,
        auth_mode="dev_login",
    )
    jwt_token = create_portal_token(user)
    set_portal_auth_cookie(response, jwt_token)
    assigned_open_count = _count_assigned_open(session, user.email)

    return {
        "status": "ok",
        "authenticated": True,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "auth_mode": user.auth_mode,
        "assigned_open_count": assigned_open_count,
        "token": jwt_token,
        "user": {
            "email": user.email,
            "name": user.name,
            "role": user.role,
            "auth_mode": user.auth_mode,
            "assigned_open_count": assigned_open_count,
        },
    }


@router.get("/auth/me")
def get_current_portal_user(
    user: AnalystDep,
    session: SessionDep,
) -> dict[str, Any]:
    """Return the authenticated portal user's identity, role, and open assigned review count."""
    assigned_open_count = _count_assigned_open(session, user.email)
    return {
        "status": "ok",
        "authenticated": True,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "auth_mode": user.auth_mode,
        "assigned_open_count": assigned_open_count,
        "user": {
            "email": user.email,
            "name": user.name,
            "role": user.role,
            "auth_mode": user.auth_mode,
            "assigned_open_count": assigned_open_count,
        },
    }


@router.post("/auth/logout")
def logout_portal_user(response: Response) -> dict[str, Any]:
    """Clear the `biocirv_portal_token` cookie."""
    clear_portal_auth_cookie(response)
    return {
        "status": "ok",
        "authenticated": False,
    }


def _query_filtered_decisions(
    session: Session,
    user: PortalUser,
    assigned_to: str | None = None,
    decision_status: str | None = None,
    flag_type: str | None = None,
    resource_name: str | None = None,
    analysis_type: str | None = None,
    parameter_name: str | None = None,
    synced_to_gsheet: bool | None = None,
) -> list[QcReviewDecision]:
    stmt = select(QcReviewDecision)
    rows = list(session.exec(stmt).all())

    allowed_flags: set[str] | None = None
    if flag_type is not None and flag_type.strip():
        allowed_flags = {
            f.strip().lower() for f in flag_type.split(",") if f.strip()
        }

    if not allowed_flags or "bug_report" not in allowed_flags:
        rows = [
            r
            for r in rows
            if (r.record_table or "").strip().lower() != "portal_bug_report"
        ]

    if assigned_to is not None and assigned_to.strip():
        target = assigned_to.strip().lower()
        if target == "me":
            rows = [
                r
                for r in rows
                if (r.assigned_to_email or "").strip().lower() == user.email.lower()
            ]
        elif target in {"unassigned", "none"}:
            rows = [r for r in rows if not (r.assigned_to_email or "").strip()]
        else:
            rows = [
                r
                for r in rows
                if (r.assigned_to_email or "").strip().lower() == target
            ]

    if decision_status is not None and decision_status.strip():
        allowed_statuses = {
            s.strip().lower() for s in decision_status.split(",") if s.strip()
        }
        rows = [
            r
            for r in rows
            if (r.decision_status or "").strip().lower() in allowed_statuses
        ]

    if allowed_flags is not None:
        rows = [
            r for r in rows if (r.flag_type or "").strip().lower() in allowed_flags
        ]

    if resource_name is not None and resource_name.strip():
        res_norm = resource_name.strip().lower()
        rows = [
            r for r in rows if (r.resource_name or "").strip().lower() == res_norm
        ]

    if analysis_type is not None and analysis_type.strip():
        _, query_domain = normalize_analysis_domain(None, analysis_type)
        rows = [
            r
            for r in rows
            if normalize_analysis_domain(r.record_table, r.analysis_type)[1]
            == query_domain
            or (r.analysis_type or "").strip().lower()
            == analysis_type.strip().lower()
        ]

    if parameter_name is not None and parameter_name.strip():
        param_norm = parameter_name.strip().lower()
        rows = [
            r for r in rows if (r.parameter_name or "").strip().lower() == param_norm
        ]

    if synced_to_gsheet is not None:
        rows = [r for r in rows if bool(r.synced_to_gsheet) is bool(synced_to_gsheet)]

    rows.sort(
        key=lambda d: (
            d.updated_at or datetime.min.replace(tzinfo=timezone.utc),
            d.id or 0,
        ),
        reverse=True,
    )
    return rows


@router.get("/decisions")
@router.get("/findings")
def list_qc_decisions(
    user: AnalystDep,
    session: SessionDep,
    assigned_to: str | None = Query(
        default=None,
        description="Filter by 'me', 'unassigned', or a specific analyst email.",
    ),
    status_filter: str | None = Query(
        default=None,
        alias="status",
        description="Filter by decision_status (e.g. 'open', 'in_review', 'needs_retest', 'resolved').",
    ),
    decision_status: str | None = Query(default=None),
    flag_type: str | None = Query(default=None),
    resource_name: str | None = Query(default=None),
    analysis_type: str | None = Query(default=None),
    parameter_name: str | None = Query(default=None),
    synced_to_gsheet: bool | None = Query(default=None),
) -> dict[str, Any]:
    """List QC review decisions with optional queue and facet filters."""
    effective_status = decision_status or status_filter
    rows = _query_filtered_decisions(
        session=session,
        user=user,
        assigned_to=assigned_to,
        decision_status=effective_status,
        flag_type=flag_type,
        resource_name=resource_name,
        analysis_type=analysis_type,
        parameter_name=parameter_name,
        synced_to_gsheet=synced_to_gsheet,
    )
    serialized = [serialize_decision(r) for r in rows]
    return {
        "status": "ok",
        "count": len(serialized),
        "decisions": serialized,
        "items": serialized,
    }


@router.post("/decisions")
def create_or_update_stage1_decision(
    payload: Stage1DecisionRequest,
    user: AnalystDep,
    session: SessionDep,
) -> dict[str, Any]:
    """Record a Stage 1 QC review decision (`analyst` or `admin`).

    Immediately updates `qc_review_decision`, the analytical record table in PostgreSQL,
    and the seed CSV, while setting `synced_to_gsheet = False`.
    """
    all_record_ids: list[str] = []
    for rlist in (payload.record_ids, payload.target_record_ids):
        if rlist:
            for rid in rlist:
                cleaned_rid = str(rid).strip() if rid is not None else ""
                if cleaned_rid and cleaned_rid not in all_record_ids:
                    all_record_ids.append(cleaned_rid)
    primary_record_id = (payload.record_id or "").strip()
    if not primary_record_id and all_record_ids:
        primary_record_id = all_record_ids[0]
    if not primary_record_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either record_id or record_ids must be provided.",
        )

    assigned = payload.assigned_to_email
    if assigned and assigned.strip().lower() == "me":
        assigned = user.email

    normalized_group_key = (
        normalize_replicate_group_key(payload.replicate_group_key)
        if payload.replicate_group_key and payload.replicate_group_key.strip()
        else payload.replicate_group_key
    )

    effective_action = payload.decision_action or payload.decision or payload.new_qc_status
    effective_old_qc_pass = (
        payload.old_qc_pass if payload.old_qc_pass is not None else payload.previous_qc_status
    )
    effective_new_qc_pass: str | None
    if payload.new_qc_pass is not None:
        norm_qc = str(payload.new_qc_pass).strip().lower()
        if norm_qc in {"pass", "fail", "provisional", "in_review", "retest"}:
            effective_new_qc_pass = norm_qc
        elif norm_qc in {
            "qc_pass",
            "keep",
            "approve_pass",
            "approve",
            "keep_pass",
            "flip_to_pass",
            "trace_ignore",
        }:
            effective_new_qc_pass = "pass"
        elif norm_qc in {
            "qc_fail",
            "exclude_qc_fail",
            "flag_fail",
            "reject_fail",
            "reject",
            "flip_to_fail",
        }:
            effective_new_qc_pass = "fail"
        elif norm_qc in {
            "re_assay",
            "keep_note",
            "accept_with_note",
            "pending",
            "open",
            "defer",
            "",
        }:
            effective_new_qc_pass = None
        else:
            effective_new_qc_pass = payload.new_qc_pass
    elif payload.new_qc_status is not None:
        norm_qc = str(payload.new_qc_status).strip().lower()
        if norm_qc in {
            "provisional",
            "in_review",
            "re_assay",
            "needs_retest",
            "retest",
            "keep_note",
            "accept_with_note",
            "pending",
            "open",
            "defer",
            "",
        }:
            effective_new_qc_pass = None
        elif norm_qc in {
            "pass",
            "qc_pass",
            "keep",
            "approve_pass",
            "approve",
            "keep_pass",
            "flip_to_pass",
            "trace_ignore",
        }:
            effective_new_qc_pass = "pass"
        elif norm_qc in {
            "fail",
            "qc_fail",
            "exclude_qc_fail",
            "flag_fail",
            "reject_fail",
            "reject",
            "flip_to_fail",
        }:
            effective_new_qc_pass = "fail"
        else:
            effective_new_qc_pass = payload.new_qc_status
    else:
        effective_new_qc_pass = None

    raw_status = payload.decision_status or payload.status
    if raw_status and raw_status.strip().lower() in {"pending", "provisional"}:
        effective_status: str | None = None
    else:
        effective_status = raw_status

    effective_rationale = (
        payload.rationale_chips if payload.rationale_chips is not None else payload.rationale_tags
    )
    effective_note = payload.review_note if payload.review_note else (payload.audit_note or "")

    decision, updated_record_ids = record_stage1_decision(
        session=session,
        actor_email=user.email,
        decision_id=payload.decision_id or payload.id,
        record_table=payload.record_table,
        record_id=primary_record_id,
        record_ids=all_record_ids or [primary_record_id],
        replicate_group_key=normalized_group_key,
        resource_name=payload.resource_name,
        analysis_type=payload.analysis_type,
        parameter_name=payload.parameter_name,
        flag_type=payload.flag_type,
        flag_trigger_value=payload.flag_trigger_value,
        old_qc_pass=effective_old_qc_pass,
        new_qc_pass=effective_new_qc_pass,
        decision_action=effective_action,
        decision_status=effective_status,
        rationale_chips=effective_rationale,
        review_note=effective_note,
        assigned_to_email=assigned,
        scope=payload.scope,
    )
    serialized = serialize_decision(decision)
    return {
        "status": "ok",
        "decision": serialized,
        "updated_record_ids": updated_record_ids,
        "synced_to_gsheet": False,
    }


@router.post("/tray-to-workbench")
@router.post("/findings")
def send_selection_tray_to_workbench(
    payload: TrayToWorkbenchRequest,
    user: AnalystDep,
    session: SessionDep,
) -> dict[str, Any]:
    """Create or update open/in_review `QcReviewDecision` rows from the Products 2 & 3 Selection & Export Tray."""
    items_to_process: list[TrayWorkbenchItem] = []
    if payload.items:
        items_to_process.extend(payload.items)
    else:
        items_to_process.append(
            TrayWorkbenchItem(
                record_table=payload.record_table,
                record_id=payload.record_id,
                record_ids=payload.record_ids,
                replicate_group_key=payload.replicate_group_key,
                resource_name=payload.resource_name,
                analysis_type=payload.analysis_type,
                parameter_name=payload.parameter_name,
                flag_type=payload.flag_type,
                flag_trigger_value=payload.flag_trigger_value,
                old_qc_pass=payload.old_qc_pass,
                decision_status=payload.decision_status,
                decision_action=payload.decision_action,
                source_label=payload.source_label,
                scope=payload.scope,
                triage_scope=payload.triage_scope,
                rationale_chips=payload.rationale_chips,
                assigned_to_email=payload.assigned_to_email,
                review_note=payload.review_note,
            )
        )

    created_decisions: list[QcReviewDecision] = []
    for item in items_to_process:
        rids = [str(r).strip() for r in (item.record_ids or []) if str(r).strip()]
        if item.record_id and item.record_id.strip() not in rids:
            rids.insert(0, item.record_id.strip())
        if not rids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Each tray item must include record_id or record_ids.",
            )

        assigned = item.assigned_to_email or payload.assigned_to_email
        if assigned and assigned.strip().lower() == "me":
            assigned = user.email

        raw_group_key = item.replicate_group_key or payload.replicate_group_key
        normalized_group_key = (
            normalize_replicate_group_key(raw_group_key)
            if raw_group_key and raw_group_key.strip()
            else raw_group_key
        )

        effective_flag_type = (
            item.flag_type or payload.flag_type or "analyst_flagged"
        ).strip()
        effective_source = (item.source_label or payload.source_label or "").strip()
        if effective_flag_type == "analyst_flagged" and effective_source:
            src_lower = effective_source.lower()
            if (
                "page 3" in src_lower
                or "visualizer" in src_lower
                or "explorer" in src_lower
            ):
                effective_flag_type = "visualizer_flagged"
            elif (
                "page 2" in src_lower
                or "statistical" in src_lower
                or "outlier" in src_lower
                or "snapshot" in src_lower
            ):
                effective_flag_type = "stat_snapshot_flagged"

        effective_status = (
            item.decision_status or payload.decision_status or "open"
        ).strip().lower()
        effective_action = (
            item.decision_action or payload.decision_action or "flag_for_review"
        ).strip()
        effective_rationale = (
            item.rationale_chips
            if item.rationale_chips is not None
            else payload.rationale_chips
        )

        for rid in rids:
            decision, _ = record_stage1_decision(
                session=session,
                actor_email=user.email,
                record_table=item.record_table or payload.record_table,
                record_id=rid,
                record_ids=[rid],
                replicate_group_key=normalized_group_key,
                resource_name=item.resource_name or payload.resource_name,
                analysis_type=item.analysis_type or payload.analysis_type,
                parameter_name=item.parameter_name or payload.parameter_name,
                flag_type=effective_flag_type,
                flag_trigger_value=item.flag_trigger_value
                or payload.flag_trigger_value,
                old_qc_pass=item.old_qc_pass or payload.old_qc_pass,
                new_qc_pass=None,
                decision_action=effective_action,
                decision_status=effective_status,
                rationale_chips=effective_rationale,
                review_note=item.review_note
                or payload.review_note
                or "Flagged from Selection & Export Tray",
                assigned_to_email=assigned,
            )
            created_decisions.append(decision)

    serialized_list = [serialize_decision(d) for d in created_decisions]
    first_id = created_decisions[0].id if created_decisions else None
    workbench_url = (
        f"/v1/dashboards/metadata/resource_audit_workbench.html?decision_id={first_id}"
        if first_id is not None
        else "/v1/dashboards/metadata/resource_audit_workbench.html"
    )
    return {
        "status": "ok",
        "created_count": len(serialized_list),
        "decision_id": first_id,
        "decision_ids": [d.id for d in created_decisions if d.id is not None],
        "workbench_url": workbench_url,
        "decisions": serialized_list,
    }


@router.patch("/decisions/{decision_id}/assign")
def assign_qc_decision(
    decision_id: int,
    payload: AssignDecisionRequest,
    user: AnalystDep,
    session: SessionDep,
) -> dict[str, Any]:
    """Assign or unassign a `QcReviewDecision` (and any replicate-group siblings) to an analyst email."""
    decision = session.get(QcReviewDecision, decision_id)
    if decision is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"QC decision {decision_id} not found.",
        )

    raw_target = (payload.assigned_to_email or "").strip().lower()
    resolved_assignee: str | None
    if raw_target == "me":
        resolved_assignee = user.email.lower()
    elif not raw_target or raw_target in {"unassigned", "none", "null"}:
        resolved_assignee = None
    else:
        resolved_assignee = raw_target

    group_decisions: list[QcReviewDecision] = [decision]
    clean_scope = (payload.scope or "group").strip().lower()
    if clean_scope not in {"row", "single", "single_record"}:
        if decision.replicate_group_key and decision.replicate_group_key.strip():
            siblings = list(
                session.exec(
                    select(QcReviewDecision).where(
                        QcReviewDecision.record_table == decision.record_table,
                        QcReviewDecision.replicate_group_key
                        == decision.replicate_group_key,
                    )
                ).all()
            )
            for sib in siblings:
                if all(sib.id != d.id for d in group_decisions):
                    group_decisions.append(sib)
        if payload.record_ids:
            norm_rids = [
                str(r).strip() for r in payload.record_ids if r and str(r).strip()
            ]
            if norm_rids:
                by_rid = list(
                    session.exec(
                        select(QcReviewDecision).where(
                            QcReviewDecision.record_table == decision.record_table,
                            QcReviewDecision.record_id.in_(norm_rids),
                        )
                    ).all()
                )
                for sib in by_rid:
                    if all(sib.id != d.id for d in group_decisions):
                        group_decisions.append(sib)

    now = datetime.now(timezone.utc)
    for sib in group_decisions:
        sib.assigned_to_email = resolved_assignee
        sib.updated_at = now
        session.add(sib)

    session.commit()
    for sib in group_decisions:
        session.refresh(sib)
        append_or_update_seed_csv(sib)

    return {
        "status": "ok",
        "decision": serialize_decision(decision),
        "decisions": [serialize_decision(d) for d in group_decisions],
        "updated_decision_ids": [
            d.id for d in group_decisions if d.id is not None
        ],
    }


@router.post("/decisions/assign-batch")
def assign_qc_decisions_batch(
    payload: BatchAssignRequest,
    user: AnalystDep,
    session: SessionDep,
) -> dict[str, Any]:
    """Atomically bulk-assign multiple existing or static-candidate QC flags to an analyst."""
    raw_target = (payload.assigned_to_email or "").strip().lower()
    if raw_target == "me":
        target_email = user.email.strip().lower()
    else:
        target_email = raw_target

    if not target_email or target_email in {"unassigned", "none", "null"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Non-empty assigned_to_email is required for batch assignment.",
        )

    if not payload.items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one item is required for batch assignment.",
        )

    if len(payload.items) > 500:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Batch assignment cannot exceed 500 items per request.",
        )

    actor_email_clean = (
        (payload.assigned_by_email or "").strip().lower()
        or user.email.strip().lower()
    )
    now_utc = datetime.now(timezone.utc)
    now_iso = now_utc.isoformat().replace("+00:00", "Z")
    audit_entry = {
        "action": "bulk_assign",
        "assigned_to_email": target_email,
        "assigned_by_email": actor_email_clean,
        "actor_email": actor_email_clean,
        "timestamp": now_iso,
    }

    all_db_rows = [
        r
        for r in session.exec(select(QcReviewDecision)).all()
        if (r.record_table or "").strip().lower() != "portal_bug_report"
    ]
    assigned_decisions: list[QcReviewDecision] = []

    for item in payload.items:
        dom_slug = canonical_domain_slug(item.record_table or item.analysis_type)
        if dom_slug != "unknown":
            record_table = f"{dom_slug}_record"
        else:
            raw_tbl = (item.record_table or "proximate_record").strip().lower()
            record_table = raw_tbl if raw_tbl.endswith("_record") else f"{raw_tbl}_record"

        all_rids = [str(r).strip() for r in (item.record_ids or []) if str(r).strip()]
        primary_rid = (item.record_id or "").strip() or (all_rids[0] if all_rids else "")
        normalized_group_key = (
            normalize_replicate_group_key(item.replicate_group_key)
            if item.replicate_group_key and item.replicate_group_key.strip()
            else None
        )

        existing: QcReviewDecision | None = None
        if isinstance(item.id, int):
            existing = session.get(QcReviewDecision, item.id)
        elif isinstance(item.decision_id, int):
            existing = session.get(QcReviewDecision, item.decision_id)
        elif isinstance(item.decision_id, str):
            raw_id_str = item.decision_id.strip()
            if raw_id_str.isdigit():
                existing = session.get(QcReviewDecision, int(raw_id_str))
            elif raw_id_str.upper().startswith("QC-DB-"):
                suffix = raw_id_str[6:].strip()
                if suffix.isdigit():
                    existing = session.get(QcReviewDecision, int(suffix))

        if existing is None and primary_rid:
            for row in all_db_rows:
                if (
                    (row.record_table or "").strip().lower() == record_table.lower()
                    and str(row.record_id or "").strip() == primary_rid
                ):
                    existing = row
                    break

        if existing is None and normalized_group_key:
            for row in all_db_rows:
                if row.replicate_group_key and matches_replicate_group_key(
                    row.replicate_group_key, normalized_group_key
                ):
                    existing = row
                    break

        if (
            existing is None
            and isinstance(item.decision_id, str)
            and not primary_rid
            and not normalized_group_key
        ):
            raw_id_str = item.decision_id.strip().upper()
            if raw_id_str.startswith("QC-") and raw_id_str[3:].isdigit():
                existing = session.get(QcReviewDecision, int(raw_id_str[3:]))

        effective_note = (item.review_note or payload.review_note or "").strip()

        if existing is not None:
            existing.assigned_to_email = target_email
            current_status = (existing.decision_status or "open").strip().lower()
            if current_status in {"", "open", "pending"}:
                existing.decision_status = "in_review"
            if effective_note:
                existing.review_note = effective_note
            existing.updated_at = datetime.now(timezone.utc)
            session.add(existing)
            session.commit()
            session.refresh(existing)
            append_or_update_seed_csv(existing)
            assigned_decisions.append(existing)
        else:
            fallback_rid = primary_rid or str(item.decision_id or "0").strip()
            if fallback_rid not in all_rids:
                all_rids.insert(0, fallback_rid)
            group_key = normalized_group_key or normalize_replicate_group_key(
                f"{item.analysis_type or record_table}||{item.resource_name or 'unknown'}||||||{item.parameter_name or ''}"
            )
            created, _ = record_stage1_decision(
                session=session,
                actor_email=actor_email_clean,
                record_table=record_table,
                record_id=fallback_rid,
                record_ids=all_rids,
                replicate_group_key=group_key,
                resource_name=(item.resource_name or "unknown").strip() or "unknown",
                analysis_type=item.analysis_type,
                parameter_name=item.parameter_name,
                flag_type=(item.flag_type or "statistical_outlier").strip()
                or "statistical_outlier",
                flag_trigger_value=item.flag_trigger_value,
                old_qc_pass=item.old_qc_pass,
                new_qc_pass=None,
                decision_action="flag_for_review",
                decision_status="in_review",
                review_note=effective_note or f"Bulk-assigned to {target_email}",
                assigned_to_email=target_email,
                scope="row",
            )
            all_db_rows.append(created)
            assigned_decisions.append(created)

    serialized_list = [
        {
            **serialize_decision(d),
            "assigned_by_email": actor_email_clean,
            "audit_history": [dict(audit_entry, decision_id=d.id)],
        }
        for d in assigned_decisions
    ]
    return {
        "status": "ok",
        "assigned_count": len(serialized_list),
        "assigned_to_email": target_email,
        "assigned_by_email": actor_email_clean,
        "audit_history": [dict(audit_entry)],
        "decisions": serialized_list,
    }


@router.post("/decisions/{decision_id}/revert")
def revert_qc_decision_endpoint(
    decision_id: int,
    user: AnalystDep,
    session: SessionDep,
    payload: RevertDecisionRequest | None = Body(default=None),
) -> dict[str, Any]:
    """Revert a previously saved QC decision (`analyst` or `admin`) back to `open` and restore `old_qc_pass`."""
    req = payload or RevertDecisionRequest()
    reason = (
        req.review_note
        or req.note
        or req.reason
        or "Reverted to open review queue"
    ).strip()
    should_sync = (
        req.sync_gsheet if req.sync_gsheet is not None else req.sync_to_gsheet
    )
    try:
        return revert_qc_decision(
            session=session,
            decision_id=decision_id,
            actor_email=user.email,
            reason=reason,
            sync_to_gsheet=bool(should_sync),
            is_admin=(user.role == "admin"),
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get("/summary")
def get_qc_review_summary(
    user: AnalystDep,
    session: SessionDep,
) -> dict[str, Any]:
    """Return aggregate queue counts for the QC Audit Workbench."""
    rows = [
        r
        for r in session.exec(select(QcReviewDecision)).all()
        if (r.record_table or "").strip().lower() != "portal_bug_report"
    ]
    by_status: dict[str, int] = {}
    by_flag_type: dict[str, int] = {}
    by_resource: dict[str, int] = {}
    assigned_to_me_open = 0
    unassigned_open = 0
    pending_gsheet_sync = 0
    synced_to_gsheet = 0

    for r in rows:
        st = (r.decision_status or "open").strip().lower()
        by_status[st] = by_status.get(st, 0) + 1

        ft = (r.flag_type or "analyst_flagged").strip().lower()
        by_flag_type[ft] = by_flag_type.get(ft, 0) + 1

        res = (r.resource_name or "unknown").strip().lower()
        by_resource[res] = by_resource.get(res, 0) + 1

        is_open_like = st in {"open", "in_review", "needs_retest"}
        assignee = (r.assigned_to_email or "").strip().lower()
        if is_open_like:
            if assignee == user.email.lower():
                assigned_to_me_open += 1
            elif not assignee:
                unassigned_open += 1

        if r.synced_to_gsheet:
            synced_to_gsheet += 1
        elif (
            st in GSHEET_SYNC_ELIGIBLE_STATUSES
            and (r.new_qc_pass or "").strip().lower() in VALID_QC_PASS_STATES
        ):
            pending_gsheet_sync += 1

    return {
        "status": "ok",
        "total_decisions": len(rows),
        "assigned_open_count": assigned_to_me_open,
        "unassigned_open_count": unassigned_open,
        "pending_gsheet_sync_count": pending_gsheet_sync,
        "synced_to_gsheet_count": synced_to_gsheet,
        "by_status": by_status,
        "by_flag_type": by_flag_type,
        "by_resource": by_resource,
    }


@router.get("/export.csv")
def export_qc_decisions_csv(
    user: AnalystDep,
    session: SessionDep,
    assigned_to: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    decision_status: str | None = Query(default=None),
    flag_type: str | None = Query(default=None),
    resource_name: str | None = Query(default=None),
    analysis_type: str | None = Query(default=None),
    synced_to_gsheet: bool | None = Query(default=None),
) -> PlainTextResponse:
    """Export filtered `QcReviewDecision` rows as a CSV attachment."""
    rows = _query_filtered_decisions(
        session=session,
        user=user,
        assigned_to=assigned_to,
        decision_status=decision_status or status_filter,
        flag_type=flag_type,
        resource_name=resource_name,
        analysis_type=analysis_type,
        synced_to_gsheet=synced_to_gsheet,
    )
    csv_text = export_decisions_to_csv_string(rows)
    return PlainTextResponse(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="qc_review_decisions.csv"'
        },
    )


CustomWriterDep = Annotated[
    Callable[[QcReviewDecision, str, str, str, str], None] | None,
    Depends(get_gsheet_custom_writer),
]


@router.get("/gsheet-health")
@router.get("/gsheet-sync/health")
def get_gsheet_writeback_health(
    admin: AdminDep,
) -> dict[str, Any]:
    """Admin-only diagnostic endpoint: inspect Google Sheets credentials, service account, and target sheets."""
    return diagnose_gsheet_writeback()


@router.post("/decisions/{decision_id}/sync-gsheet")
def sync_decision_to_gsheet_endpoint(
    decision_id: int,
    admin: AdminDep,
    session: SessionDep,
    custom_writer: CustomWriterDep,
) -> dict[str, Any]:
    """Admin-only Stage 2 endpoint: sync a single resolved QC decision to Google Sheets."""
    try:
        return sync_single_decision_to_gsheet(
            session=session,
            decision_id=decision_id,
            admin_email=admin.email,
            custom_writer=custom_writer,
        )
    except HTTPException:
        raise
    except Exception as exc:
        err_msg = f"Stage 2 Google Sheets write-back error ({type(exc).__name__}): {exc}"
        return {
            "status": "error",
            "decision_id": decision_id,
            "synced_to_gsheet": False,
            "sync_error": err_msg,
            "detail": err_msg,
        }


@router.post("/decisions/sync-gsheet-batch")
def sync_pending_decisions_batch_endpoint(
    admin: AdminDep,
    session: SessionDep,
    custom_writer: CustomWriterDep,
    payload: BatchGSheetSyncRequest | None = Body(default=None),
) -> dict[str, Any]:
    """Admin-only Stage 2 endpoint: batch-sync pending resolved QC decisions to Google Sheets."""
    decision_ids = payload.decision_ids if payload is not None else None
    try:
        return sync_pending_decisions_batch_to_gsheet(
            session=session,
            admin_email=admin.email,
            decision_ids=decision_ids,
            custom_writer=custom_writer,
        )
    except HTTPException:
        raise
    except Exception as exc:
        err_msg = f"Stage 2 batch Google Sheets write-back error ({type(exc).__name__}): {exc}"
        return {
            "status": "error",
            "synced_count": 0,
            "failed_count": len(decision_ids) if decision_ids else 1,
            "synced_to_gsheet": False,
            "sync_error": err_msg,
            "detail": err_msg,
            "results": [],
        }


class GitHubIssueRequest(BaseModel):
    """Request payload for `/v1/qc/github-issue` from the dashboard Report a Bug modal."""

    title: str = Field(default="BioCirV Dashboard Bug Report")
    category: str = Field(default="UI / Chart Rendering Bug")
    description: str = Field(default="")
    expected_behavior: str = Field(default="")
    page: str = Field(default="Dashboard")
    resource: str = Field(default="all")
    domain_tab: str = Field(default="overview")
    qc_filter: str = Field(default="pass")
    query_string: str = Field(default="(none)")
    create_via_api: bool = Field(default=True)


@router.post("/github-issue")
def create_github_bug_issue(
    payload: GitHubIssueRequest,
    request: Request,
    session: SessionDep,
) -> dict[str, Any]:
    """Create a GitHub issue via REST API when `GITHUB_TOKEN` is set, persist to `qc_review_decision`, and return a pre-filled issue URL."""
    repo = (
        os.getenv("GITHUB_REPO", "sustainability-software-lab/ca-biositing").strip()
        or "sustainability-software-lab/ca-biositing"
    )
    clean_title = payload.title.strip() or f"[Dashboard Bug] {payload.category} on {payload.page}"
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    body_lines = [
        "### Dashboard Bug / Data QC Report",
        "",
        f"- **Category:** {payload.category}",
        f"- **Dashboard Page:** {payload.page}",
        f"- **Active Resource:** `{payload.resource}`",
        f"- **Active Tab / Domain:** `{payload.domain_tab}`",
        f"- **Active QC Filter:** `{payload.qc_filter}`",
        f"- **URL Query State:** `{payload.query_string}`",
        f"- **Timestamp (UTC):** `{now_iso}`",
        "",
        "### Observed Behavior / Steps to Reproduce",
        payload.description.strip() or "_Please describe what happened..._",
        "",
        "### Expected Behavior",
        payload.expected_behavior.strip() or "_Optional: describe what you expected to see._",
    ]
    body_markdown = "\n".join(body_lines)
    query = urlencode(
        {
            "title": clean_title,
            "body": body_markdown,
            "labels": "bug,dashboard",
        }
    )
    fallback_url = f"https://github.com/{repo}/issues/new?{query}"

    try:
        portal_user = require_portal_analyst(request)
        actor_email = portal_user.email
    except Exception:
        actor_email = "analyst@lbl.gov"

    github_token = (os.getenv("GITHUB_TOKEN") or "").strip()
    created_via_api = False
    issue_number: int | None = None
    issue_url = fallback_url
    api_error: str | None = None

    if not payload.create_via_api or not github_token:
        api_error = (
            "GITHUB_TOKEN not configured"
            if not github_token
            else "create_via_api disabled"
        )
    else:
        api_url = f"https://api.github.com/repos/{repo}/issues"
        req_data = json.dumps(
            {
                "title": clean_title,
                "body": body_markdown,
                "labels": ["bug", "dashboard"],
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            api_url,
            data=req_data,
            headers={
                "Authorization": f"Bearer {github_token}",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "User-Agent": "ca-biositing-qc-portal",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:  # noqa: S310
                resp_payload = json.loads(resp.read().decode("utf-8"))
                if not isinstance(resp_payload, dict):
                    raise ValueError(
                        "Unexpected non-object response from GitHub Issues API (check GITHUB_REPO redirect)"
                    )
                created_via_api = True
                raw_num = resp_payload.get("number")
                issue_number = int(raw_num) if raw_num is not None else None
                issue_url = resp_payload.get("html_url") or fallback_url
        except Exception as exc:
            created_via_api = False
            issue_url = fallback_url
            api_error = str(exc)

    bug_record_id = (
        f"GH-{issue_number}"
        if issue_number is not None
        else f"BUG-{int(now.timestamp() * 1_000_000)}"
    )
    page_slug = (payload.page or "dashboard").strip().lower() or "dashboard"
    cat_slug = (payload.category or "bug").strip().lower() or "bug"
    group_key = f"portal_bug_report::{page_slug}::{cat_slug}"

    note_parts = [f"[{clean_title}]"]
    if payload.description.strip():
        note_parts.append(payload.description.strip())
    if payload.expected_behavior.strip():
        note_parts.append(f"Expected: {payload.expected_behavior.strip()}")
    if payload.query_string and payload.query_string.strip() not in {"", "(none)"}:
        note_parts.append(f"Query: {payload.query_string.strip()}")
    if issue_url:
        note_parts.append(f"GitHub: {issue_url}")
    review_note_text = " | ".join(note_parts)

    decision, _ = record_stage1_decision(
        session=session,
        actor_email=actor_email,
        record_table="portal_bug_report",
        record_id=bug_record_id,
        record_ids=[bug_record_id],
        replicate_group_key=group_key,
        resource_name=(payload.resource or "all").strip() or "all",
        analysis_type=None,
        parameter_name=(payload.page or "Dashboard").strip() or "Dashboard",
        flag_type="bug_report",
        flag_trigger_value=(payload.category or "UI / Chart Rendering Bug").strip(),
        old_qc_pass=None,
        new_qc_pass=None,
        decision_action="flag_for_review",
        decision_status="open",
        rationale_chips=[payload.category] if payload.category else ["bug_report"],
        review_note=review_note_text,
    )
    decision.analysis_type = (payload.domain_tab or "portal").strip() or "portal"
    session.add(decision)
    session.commit()
    session.refresh(decision)
    append_or_update_seed_csv(decision)

    result: dict[str, Any] = {
        "status": "ok",
        "persisted": True,
        "decision_id": decision.id,
        "bug_record_id": decision.record_id,
        "created_via_api": created_via_api,
        "issue_url": issue_url,
        "fallback_url": fallback_url,
    }
    if issue_number is not None:
        result["issue_number"] = issue_number
    if api_error is not None:
        result["api_error"] = api_error
    return result


@router.get("/bug-issues")
def list_portal_bug_issues(
    session: SessionDep,
) -> dict[str, Any]:
    """List portal bug reports persisted in `qc_review_decision` (`record_table='portal_bug_report'`)."""
    stmt = (
        select(QcReviewDecision)
        .where(QcReviewDecision.record_table == "portal_bug_report")
        .order_by(QcReviewDecision.id.desc())
    )
    rows = list(session.exec(stmt).all())
    serialized = [serialize_decision(r) for r in rows]
    return {
        "status": "ok",
        "count": len(serialized),
        "bug_issues": serialized,
        "items": serialized,
    }
