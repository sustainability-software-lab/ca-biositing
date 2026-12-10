"""Google Drive / Google Sheets sharing preflight verification for pipeline extractors.

Discovers all Google Sheets and Google Drive files referenced by ETL extractors
under ``ca_biositing.pipeline.etl.extract`` using AST inspection, then verifies
that each target is visible to the configured service account via the Google
Drive v3 API.
"""

from __future__ import annotations

import ast
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Optional

GOOGLE_SHEET_MIME = "application/vnd.google-apps.spreadsheet"
DRIVE_READONLY_SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
_DRIVE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{20,}$")
_SKIP_FILES = {"__init__.py", "factory.py"}


@dataclass(frozen=True)
class DriveTarget:
    """A Google Sheet or Drive file referenced by one or more pipeline extractors."""

    identifier: str
    kind: str  # "gsheet" or "gdrive_file"
    lookup_by: str  # "name", "id", or "name_or_id"
    mime_type: Optional[str] = None
    display_name: Optional[str] = None
    sources: tuple[str, ...] = ()

    def label(self) -> str:
        """Return a human-readable label for reporting."""
        if self.display_name and self.display_name != self.identifier:
            return f"{self.display_name} (id={self.identifier})"
        if self.lookup_by == "id":
            return f"id={self.identifier}"
        return self.identifier


@dataclass
class DiscoveryResult:
    """Result of scanning extractor modules for Drive/Sheet references."""

    targets: list[DriveTarget] = field(default_factory=list)
    skipped_extractors: list[str] = field(default_factory=list)


@dataclass
class SharingCheckResult:
    """Result of checking Drive visibility for all discovered targets."""

    client_email: str
    verified: list[DriveTarget] = field(default_factory=list)
    missing: list[DriveTarget] = field(default_factory=list)
    skipped_extractors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Return True when every target is visible to the service account."""
        return len(self.missing) == 0


def default_extract_dir() -> Path:
    """Resolve the pipeline ``etl/extract`` directory from the installed package."""
    import ca_biositing.pipeline.etl.extract as extract_pkg

    return Path(extract_pkg.__file__).resolve().parent


def default_flows_dir(extract_dir: Path) -> Optional[Path]:
    """Resolve the sibling ``flows`` directory relative to ``etl/extract``."""
    candidate = extract_dir.parent.parent / "flows"
    return candidate if candidate.is_dir() else None


def _find_active_extractor_stems(flows_dir: Path) -> set[str]:
    """Return extractor module stems referenced in any flow module."""
    flow_sources = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(flows_dir.glob("*.py"))
        if path.name != "__init__.py"
    )
    return set(re.findall(r"\b[a-zA-Z_][a-zA-Z0-9_]*\b", flow_sources))


def _str_constant(node: ast.AST) -> Optional[str]:
    """Return the string value if ``node`` is a non-empty string literal."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value:
        return node.value
    return None


def _extract_targets_from_file(path: Path) -> list[DriveTarget]:
    """Parse a single extractor module and return its Drive/Sheet targets."""
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    rel_name = path.name

    targets: list[DriveTarget] = []

    def _collect_from_body(body: list[ast.stmt]) -> None:
        file_names: list[str] = []
        mime_type: Optional[str] = None
        for stmt in body:
            if isinstance(stmt, ast.Assign):
                val = _str_constant(stmt.value)
                if val is None:
                    continue
                for target in stmt.targets:
                    if not isinstance(target, ast.Name):
                        continue
                    if target.id == "GSHEET_NAME":
                        targets.append(
                            DriveTarget(
                                identifier=val,
                                kind="gsheet",
                                lookup_by="name_or_id",
                                mime_type=GOOGLE_SHEET_MIME,
                                sources=(rel_name,),
                            )
                        )
                    elif target.id == "GSHEET_ID":
                        targets.append(
                            DriveTarget(
                                identifier=val,
                                kind="gsheet",
                                lookup_by="id",
                                mime_type=GOOGLE_SHEET_MIME,
                                sources=(rel_name,),
                            )
                        )
                    elif target.id == "FILE_NAME":
                        file_names.append(val)
                    elif target.id == "MIME_TYPE":
                        mime_type = val
        for fname in file_names:
            targets.append(
                DriveTarget(
                    identifier=fname,
                    kind="gdrive_file",
                    lookup_by="name",
                    mime_type=mime_type,
                    sources=(rel_name,),
                )
            )

    _collect_from_body(tree.body)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _collect_from_body(node.body)

            # Inspect default arguments for patterns like billion_ton.py:
            # def extract(file_id="...", file_name="...", mime_type="...")
            args = node.args.args
            defaults = node.args.defaults
            offset = len(args) - len(defaults)
            default_map: dict[str, str] = {}
            for arg, default in zip(args[offset:], defaults):
                val = _str_constant(default)
                if val is not None:
                    default_map[arg.arg] = val

            if "file_id" in default_map:
                targets.append(
                    DriveTarget(
                        identifier=default_map["file_id"],
                        kind="gdrive_file",
                        lookup_by="id",
                        mime_type=default_map.get("mime_type"),
                        display_name=default_map.get("file_name"),
                        sources=(rel_name,),
                    )
                )

    return targets


def discover_extractor_targets(
    extract_dir: Optional[Path] = None,
    flows_dir: Optional[Path] = None,
    include_unused: bool = False,
) -> DiscoveryResult:
    """Discover all unique Google Sheets and Drive files used by extractors.

    Args:
        extract_dir: Path to ``etl/extract``. Defaults to the installed package.
        flows_dir: Optional path to ``flows`` used to identify unused extractors.
        include_unused: If True, include extractors not referenced in any flow.

    Returns:
        DiscoveryResult containing deduplicated targets and any skipped files.
    """
    resolved_extract = extract_dir or default_extract_dir()
    resolved_flows = (
        flows_dir if flows_dir is not None else default_flows_dir(resolved_extract)
    )
    active_tokens: Optional[set[str]] = None
    if not include_unused and resolved_flows is not None and resolved_flows.is_dir():
        active_tokens = _find_active_extractor_stems(resolved_flows)

    merged: dict[tuple[str, str, str, Optional[str]], dict[str, Any]] = {}
    skipped: list[str] = []

    for path in sorted(resolved_extract.glob("*.py")):
        if path.name in _SKIP_FILES:
            continue
        file_targets = _extract_targets_from_file(path)
        if not file_targets:
            continue
        if active_tokens is not None and path.stem not in active_tokens:
            skipped.append(path.name)
            continue

        for target in file_targets:
            key = (target.identifier, target.kind, target.lookup_by, target.mime_type)
            entry = merged.setdefault(
                key,
                {
                    "display_name": target.display_name,
                    "sources": set(),
                },
            )
            if not entry["display_name"] and target.display_name:
                entry["display_name"] = target.display_name
            entry["sources"].update(target.sources)

    targets = [
        DriveTarget(
            identifier=identifier,
            kind=kind,
            lookup_by=lookup_by,
            mime_type=mime_type,
            display_name=meta["display_name"],
            sources=tuple(sorted(meta["sources"])),
        )
        for (identifier, kind, lookup_by, mime_type), meta in sorted(
            merged.items(), key=lambda item: (item[0][1], item[0][0].lower())
        )
    ]

    return DiscoveryResult(targets=targets, skipped_extractors=sorted(skipped))


def read_service_account_email(credentials_path: str | Path) -> str:
    """Read ``client_email`` from a Google service account JSON file."""
    with Path(credentials_path).open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    return str(data.get("client_email", "<unknown>"))


def build_drive_service(credentials_path: str | Path) -> Any:
    """Create an authenticated Google Drive v3 API client."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    creds = service_account.Credentials.from_service_account_file(
        str(credentials_path),
        scopes=DRIVE_READONLY_SCOPES,
    )
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _list_visible_drive_files(drive_service: Any) -> list[dict[str, Any]]:
    """List all non-trashed files visible to the authenticated service account."""
    files: list[dict[str, Any]] = []
    page_token: Optional[str] = None

    while True:
        response = (
            drive_service.files()
            .list(
                q="trashed = false",
                pageSize=1000,
                fields="nextPageToken, files(id, name, mimeType)",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
                pageToken=page_token,
            )
            .execute()
        )
        files.extend(response.get("files", []))
        page_token = response.get("nextPageToken")
        if not page_token:
            break

    return files


def _check_file_by_id(drive_service: Any, file_id: str) -> bool:
    """Check whether a specific file ID is accessible and not trashed."""
    try:
        meta = (
            drive_service.files()
            .get(
                fileId=file_id,
                fields="id, name, mimeType, trashed",
                supportsAllDrives=True,
            )
            .execute()
        )
    except Exception:
        return False
    return bool(meta) and not meta.get("trashed", False)


def verify_targets_visibility(
    targets: Iterable[DriveTarget],
    drive_service: Any,
    client_email: str,
    skipped_extractors: Optional[list[str]] = None,
) -> SharingCheckResult:
    """Check visibility of ``targets`` against a Drive v3 API service."""
    visible_files = _list_visible_drive_files(drive_service)

    files_by_id: dict[str, dict[str, Any]] = {}
    files_by_name_mime: set[tuple[str, str]] = set()
    files_by_name: set[str] = set()

    for item in visible_files:
        file_id = item.get("id")
        name = item.get("name")
        mime_type = item.get("mimeType")
        if file_id:
            files_by_id[file_id] = item
        if name:
            files_by_name.add(name)
            if mime_type:
                files_by_name_mime.add((name, mime_type))

    verified: list[DriveTarget] = []
    missing: list[DriveTarget] = []

    for target in targets:
        found = False
        if target.lookup_by == "id":
            found = target.identifier in files_by_id or _check_file_by_id(
                drive_service, target.identifier
            )
        elif target.lookup_by == "name_or_id":
            if (target.identifier, GOOGLE_SHEET_MIME) in files_by_name_mime:
                found = True
            elif target.identifier in files_by_id:
                found = True
            elif _DRIVE_ID_RE.fullmatch(target.identifier):
                found = _check_file_by_id(drive_service, target.identifier)
        else:  # lookup_by == "name"
            if target.mime_type:
                found = (target.identifier, target.mime_type) in files_by_name_mime
            else:
                found = target.identifier in files_by_name

        if found:
            verified.append(target)
        else:
            missing.append(target)

    return SharingCheckResult(
        client_email=client_email,
        verified=verified,
        missing=missing,
        skipped_extractors=list(skipped_extractors or []),
    )


def check_gdrive_sharing(
    credentials_path: Optional[str | Path] = None,
    extract_dir: Optional[Path] = None,
    flows_dir: Optional[Path] = None,
    include_unused: bool = False,
    drive_service: Any = None,
) -> SharingCheckResult:
    """Run end-to-end Google Drive sharing verification for pipeline extractors."""
    resolved_creds = Path(
        credentials_path or os.getenv("CREDENTIALS_PATH", "credentials.json")
    )
    if drive_service is None and not resolved_creds.is_file():
        raise FileNotFoundError(
            f"Google service account credentials file not found: {resolved_creds}"
        )

    client_email = (
        read_service_account_email(resolved_creds)
        if resolved_creds.is_file()
        else "<mock-service-account>"
    )
    discovery = discover_extractor_targets(
        extract_dir=extract_dir,
        flows_dir=flows_dir,
        include_unused=include_unused,
    )
    service = drive_service or build_drive_service(resolved_creds)
    return verify_targets_visibility(
        targets=discovery.targets,
        drive_service=service,
        client_email=client_email,
        skipped_extractors=discovery.skipped_extractors,
    )


def format_report(result: SharingCheckResult) -> str:
    """Format a human-readable summary of the sharing verification check."""
    total = len(result.verified) + len(result.missing)
    lines = [
        f"Service account: {result.client_email}",
        f"Checked {total} Google Drive/Sheet target(s): "
        f"{len(result.verified)} accessible, {len(result.missing)} missing.",
    ]

    if result.skipped_extractors:
        lines.append(
            "Skipped unused extractor(s) (pass --include-unused to check): "
            + ", ".join(result.skipped_extractors)
        )

    if result.missing:
        lines.append("")
        lines.append(
            f"MISSING / UNSHARED FILES — share each item with Viewer access to "
            f"{result.client_email}:"
        )
        for target in result.missing:
            kind_tag = "Google Sheet" if target.kind == "gsheet" else "Drive File"
            mime_note = (
                f" [{target.mime_type}]"
                if target.kind == "gdrive_file" and target.mime_type
                else ""
            )
            sources = ", ".join(target.sources)
            lines.append(
                f"  - [{kind_tag}] {target.label()}{mime_note} (referenced by: {sources})"
            )
    else:
        lines.append("All required Google Sheets and Drive files are accessible.")

    return "\n".join(lines)
