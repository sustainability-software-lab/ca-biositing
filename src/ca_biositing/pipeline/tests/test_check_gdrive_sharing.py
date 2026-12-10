"""Unit tests for Google Drive sharing preflight verification."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from ca_biositing.pipeline.utils.gdrive_sharing_check import (
    GOOGLE_SHEET_MIME,
    DriveTarget,
    check_gdrive_sharing,
    discover_extractor_targets,
    format_report,
    verify_targets_visibility,
)


def _make_mock_drive_service(
    pages: list[list[dict[str, Any]]],
    get_responses: dict[str, dict[str, Any] | Exception] | None = None,
) -> MagicMock:
    """Create a mock Google Drive v3 service supporting paginated list() and get()."""
    service = MagicMock()
    files_resource = MagicMock()
    service.files.return_value = files_resource

    page_payloads = []
    for idx, items in enumerate(pages):
        payload: dict[str, Any] = {"files": items}
        if idx < len(pages) - 1:
            payload["nextPageToken"] = f"page-{idx + 1}"
        page_payloads.append(payload)

    list_calls = [MagicMock(execute=MagicMock(return_value=p)) for p in page_payloads]
    files_resource.list.side_effect = list_calls

    get_map = get_responses or {}

    def _get_side_effect(**kwargs: Any) -> MagicMock:
        file_id = kwargs["fileId"]
        resp = get_map.get(file_id)
        req = MagicMock()
        if isinstance(resp, Exception):
            req.execute.side_effect = resp
        elif resp is None:
            req.execute.side_effect = RuntimeError("404 Not Found")
        else:
            req.execute.return_value = resp
        return req

    files_resource.get.side_effect = _get_side_effect
    return service


def _load_cli_module() -> Any:
    """Load scripts/check_gdrive_sharing.py as a module for CLI testing."""
    repo_root = Path(__file__).resolve().parents[4]
    script_path = repo_root / "scripts" / "check_gdrive_sharing.py"
    spec = importlib.util.spec_from_file_location("check_gdrive_sharing_cli", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_discover_extractor_targets_handles_all_patterns(tmp_path: Path) -> None:
    """AST discovery extracts GSHEET_NAME, GSHEET_ID, FILE_NAME, and default file_id."""
    extract_dir = tmp_path / "etl" / "extract"
    flows_dir = tmp_path / "flows"
    extract_dir.mkdir(parents=True)
    flows_dir.mkdir(parents=True)

    (extract_dir / "__init__.py").write_text("", encoding="utf-8")
    (extract_dir / "factory.py").write_text("GSHEET_NAME = 'ignored'\n", encoding="utf-8")

    # Module-level GSHEET_NAME (title)
    (extract_dir / "sheet_by_title.py").write_text(
        'GSHEET_NAME = "Static_resource_information"\n',
        encoding="utf-8",
    )
    # Module-level GSHEET_NAME (ID)
    (extract_dir / "sheet_by_key.py").write_text(
        'GSHEET_NAME = "1vHCpd14aa-Vc_WzWXxUlU6FxcI5IOR30Bi6v3Wjqon8"\n',
        encoding="utf-8",
    )
    # Module-level GSHEET_ID
    (extract_dir / "sheet_by_id.py").write_text(
        'GSHEET_ID = "13rwxml9JEC2BJOrZ7m5tRDj2zf-6tNRHEY0KvIauNOA"\n',
        encoding="utf-8",
    )
    # Function-scoped FILE_NAME + MIME_TYPE + GSHEET_NAME (infrastructure pattern)
    (extract_dir / "infra.py").write_text(
        "def extract():\n"
        '    FILE_NAME = "Landfills.csv"\n'
        '    MIME_TYPE = "text/csv"\n'
        "def extract_geo():\n"
        '    GSHEET_NAME = "address-to-geocoded"\n',
        encoding="utf-8",
    )
    # Default-argument file_id pattern (billion_ton.py)
    (extract_dir / "bt.py").write_text(
        "def extract(\n"
        '    file_id: str = "11xLy_kPTHvoqciUMy3SYA3DLCDIjkOGa",\n'
        '    file_name: str = "billionton_23_agri_download.csv",\n'
        '    mime_type: str = "text/csv",\n'
        "):\n"
        "    pass\n",
        encoding="utf-8",
    )
    # Unused extractor (not referenced in flows)
    (extract_dir / "deprecated_ext.py").write_text(
        'GSHEET_NAME = "Sampling_data_redacted"\n',
        encoding="utf-8",
    )

    (flows_dir / "active_flow.py").write_text(
        "from pkg import sheet_by_title, sheet_by_key, sheet_by_id, infra, bt\n",
        encoding="utf-8",
    )

    discovery = discover_extractor_targets(
        extract_dir=extract_dir,
        flows_dir=flows_dir,
        include_unused=False,
    )

    identifiers = {t.identifier for t in discovery.targets}
    assert identifiers == {
        "Static_resource_information",
        "1vHCpd14aa-Vc_WzWXxUlU6FxcI5IOR30Bi6v3Wjqon8",
        "13rwxml9JEC2BJOrZ7m5tRDj2zf-6tNRHEY0KvIauNOA",
        "Landfills.csv",
        "address-to-geocoded",
        "11xLy_kPTHvoqciUMy3SYA3DLCDIjkOGa",
    }
    assert discovery.skipped_extractors == ["deprecated_ext.py"]

    # With include_unused=True, deprecated_ext.py is included
    all_discovery = discover_extractor_targets(
        extract_dir=extract_dir,
        flows_dir=flows_dir,
        include_unused=True,
    )
    assert "Sampling_data_redacted" in {t.identifier for t in all_discovery.targets}
    assert all_discovery.skipped_extractors == []


def test_discover_real_repository_extractors() -> None:
    """Real pipeline extractors include expected Sheets and Drive files."""
    discovery = discover_extractor_targets(include_unused=False)
    by_id = {t.identifier: t for t in discovery.targets}

    assert "Static_resource_information" in by_id
    assert "address-to-geocoded" in by_id
    assert "Aim 1-Feedstock Collection and Processing Data-BioCirV" in by_id
    assert "Biodiesel_Plants.csv" in by_id
    assert by_id["Biodiesel_Plants.csv"].mime_type == "text/csv"
    assert "13rwxml9JEC2BJOrZ7m5tRDj2zf-6tNRHEY0KvIauNOA" in by_id
    assert "11xLy_kPTHvoqciUMy3SYA3DLCDIjkOGa" in by_id
    assert "provider_info.py" in discovery.skipped_extractors


def test_verify_targets_visibility_all_accessible_with_pagination() -> None:
    """Visibility check passes across paginated Drive listings and ID fallbacks."""
    targets = [
        DriveTarget(
            identifier="Static_resource_information",
            kind="gsheet",
            lookup_by="name_or_id",
            mime_type=GOOGLE_SHEET_MIME,
            sources=("static_resource_info.py",),
        ),
        DriveTarget(
            identifier="1vHCpd14aa-Vc_WzWXxUlU6FxcI5IOR30Bi6v3Wjqon8",
            kind="gsheet",
            lookup_by="name_or_id",
            mime_type=GOOGLE_SHEET_MIME,
            sources=("almond_nsjv.py",),
        ),
        DriveTarget(
            identifier="Landfills.csv",
            kind="gdrive_file",
            lookup_by="name",
            mime_type="text/csv",
            sources=("landfills.py",),
        ),
        DriveTarget(
            identifier="11xLy_kPTHvoqciUMy3SYA3DLCDIjkOGa",
            kind="gdrive_file",
            lookup_by="id",
            mime_type="text/csv",
            display_name="billionton_23_agri_download.csv",
            sources=("billion_ton.py",),
        ),
    ]

    drive_service = _make_mock_drive_service(
        pages=[
            [
                {
                    "id": "sheet-1",
                    "name": "Static_resource_information",
                    "mimeType": GOOGLE_SHEET_MIME,
                },
            ],
            [
                {
                    "id": "csv-1",
                    "name": "Landfills.csv",
                    "mimeType": "text/csv",
                },
                {
                    "id": "11xLy_kPTHvoqciUMy3SYA3DLCDIjkOGa",
                    "name": "billionton_23_agri_download.csv",
                    "mimeType": "text/csv",
                },
            ],
        ],
        get_responses={
            "1vHCpd14aa-Vc_WzWXxUlU6FxcI5IOR30Bi6v3Wjqon8": {
                "id": "1vHCpd14aa-Vc_WzWXxUlU6FxcI5IOR30Bi6v3Wjqon8",
                "name": "Almond NSJV",
                "mimeType": GOOGLE_SHEET_MIME,
                "trashed": False,
            }
        },
    )

    result = verify_targets_visibility(
        targets=targets,
        drive_service=drive_service,
        client_email="test-sa@biocirv-470318.iam.gserviceaccount.com",
    )

    assert result.ok
    assert len(result.verified) == 4
    assert result.missing == []


def test_verify_targets_visibility_reports_missing_and_mime_mismatch() -> None:
    """Missing sheets, trashed IDs, and MIME mismatches are reported with SA email."""
    targets = [
        DriveTarget(
            identifier="Static_resource_information",
            kind="gsheet",
            lookup_by="name_or_id",
            mime_type=GOOGLE_SHEET_MIME,
            sources=("static_resource_info.py",),
        ),
        DriveTarget(
            identifier="Landfills.csv",
            kind="gdrive_file",
            lookup_by="name",
            mime_type="text/csv",
            sources=("landfills.py",),
        ),
        DriveTarget(
            identifier="13rwxml9JEC2BJOrZ7m5tRDj2zf-6tNRHEY0KvIauNOA",
            kind="gsheet",
            lookup_by="id",
            mime_type=GOOGLE_SHEET_MIME,
            sources=("residue_factors.py",),
        ),
    ]

    drive_service = _make_mock_drive_service(
        pages=[
            [
                # Wrong MIME type for Landfills.csv
                {
                    "id": "wrong-mime",
                    "name": "Landfills.csv",
                    "mimeType": "application/octet-stream",
                }
            ]
        ],
        get_responses={
            "13rwxml9JEC2BJOrZ7m5tRDj2zf-6tNRHEY0KvIauNOA": {
                "id": "13rwxml9JEC2BJOrZ7m5tRDj2zf-6tNRHEY0KvIauNOA",
                "name": "Residue Factors",
                "mimeType": GOOGLE_SHEET_MIME,
                "trashed": True,
            }
        },
    )

    sa_email = "biocirv-staging-cr-websvc@biocirv-470318.iam.gserviceaccount.com"
    result = verify_targets_visibility(
        targets=targets,
        drive_service=drive_service,
        client_email=sa_email,
        skipped_extractors=["provider_info.py"],
    )

    assert not result.ok
    assert len(result.missing) == 3

    report = format_report(result)
    assert sa_email in report
    assert "Static_resource_information" in report
    assert "Landfills.csv" in report
    assert "13rwxml9JEC2BJOrZ7m5tRDj2zf-6tNRHEY0KvIauNOA" in report
    assert "static_resource_info.py" in report
    assert "landfills.py" in report
    assert "residue_factors.py" in report
    assert "provider_info.py" in report


def test_check_gdrive_sharing_and_cli_exit_codes(tmp_path: Path, capsys: Any) -> None:
    """CLI exits 0 on dry-run/success, 1 on missing files, and 2 on missing creds."""
    cli = _load_cli_module()

    creds_path = tmp_path / "creds.json"
    creds_path.write_text(
        json.dumps({"client_email": "sa@example.iam.gserviceaccount.com"}),
        encoding="utf-8",
    )

    extract_dir = tmp_path / "extract"
    extract_dir.mkdir()
    (extract_dir / "sample.py").write_text(
        'GSHEET_NAME = "MySheet"\n',
        encoding="utf-8",
    )

    # Dry-run succeeds without touching credentials
    rc_dry = cli.main(["--dry-run", "--extract-dir", str(extract_dir)])
    assert rc_dry == 0
    assert "MySheet" in capsys.readouterr().out

    # Missing credentials file returns exit code 2
    rc_no_creds = cli.main(
        [
            "--credentials",
            str(tmp_path / "nonexistent.json"),
            "--extract-dir",
            str(extract_dir),
        ]
    )
    assert rc_no_creds == 2
    assert "not found" in capsys.readouterr().err

    # Unshared file returns exit code 1 with SA email
    empty_service = _make_mock_drive_service(pages=[[]])
    with patch(
        "ca_biositing.pipeline.utils.gdrive_sharing_check.build_drive_service",
        return_value=empty_service,
    ):
        rc_missing = cli.main(
            ["--credentials", str(creds_path), "--extract-dir", str(extract_dir)]
        )
    assert rc_missing == 1
    out = capsys.readouterr().out
    assert "sa@example.iam.gserviceaccount.com" in out
    assert "MySheet" in out

    # Shared file returns exit code 0
    ok_service = _make_mock_drive_service(
        pages=[[{"id": "s1", "name": "MySheet", "mimeType": GOOGLE_SHEET_MIME}]]
    )
    result = check_gdrive_sharing(
        credentials_path=creds_path,
        extract_dir=extract_dir,
        drive_service=ok_service,
    )
    assert result.ok
