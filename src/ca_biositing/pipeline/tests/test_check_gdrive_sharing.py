"""Unit tests for Google Drive sharing preflight verification."""

from __future__ import annotations

import ast
import importlib.util
import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from googleapiclient.errors import HttpError

from ca_biositing.pipeline.utils.gdrive_sharing_check import (
    GOOGLE_SHEET_MIME,
    DriveTarget,
    _check_file_by_id,
    _extract_targets_from_file,
    _find_active_extractor_stems,
    check_gdrive_sharing,
    default_extract_dir,
    discover_extractor_targets,
    format_report,
    read_service_account_email,
    verify_targets_visibility,
)


def _make_http_error(status: int, reason: str = "error") -> HttpError:
    """Create a realistic googleapiclient HttpError with the given HTTP status."""
    resp = MagicMock()
    resp.status = status
    resp.reason = reason
    return HttpError(resp=resp, content=reason.encode("utf-8"))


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
            req.execute.side_effect = _make_http_error(404, "Not Found")
        else:
            req.execute.return_value = resp
        return req

    files_resource.get.side_effect = _get_side_effect
    return service


def _load_script_module(rel_path: str, module_name: str) -> Any:
    """Load a repository script file as a module for testing."""
    repo_root = Path(__file__).resolve().parents[4]
    script_path = repo_root / rel_path
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_discover_extractor_targets_handles_all_patterns(tmp_path: Path) -> None:
    """AST discovery handles GSHEET_NAME, GSHEET_ID, FILE_NAME, AnnAssign, and file_id."""
    extract_dir = tmp_path / "etl" / "extract"
    flows_dir = tmp_path / "flows"
    extract_dir.mkdir(parents=True)
    flows_dir.mkdir(parents=True)

    (extract_dir / "__init__.py").write_text("", encoding="utf-8")
    (extract_dir / "factory.py").write_text("GSHEET_NAME = 'ignored'\n", encoding="utf-8")

    (extract_dir / "sheet_by_title.py").write_text(
        'GSHEET_NAME: str = "Static_resource_information"\n',
        encoding="utf-8",
    )
    (extract_dir / "sheet_by_key.py").write_text(
        'GSHEET_NAME = "1vHCpd14aa-Vc_WzWXxUlU6FxcI5IOR30Bi6v3Wjqon8"\n',
        encoding="utf-8",
    )
    (extract_dir / "sheet_by_id.py").write_text(
        'GSHEET_ID = "13rwxml9JEC2BJOrZ7m5tRDj2zf-6tNRHEY0KvIauNOA"\n',
        encoding="utf-8",
    )
    (extract_dir / "infra.py").write_text(
        "def extract():\n"
        '    FILE_NAME = "Landfills.csv"\n'
        '    MIME_TYPE = "text/csv"\n'
        '    FILE_NAME = "Pipelines.geojson"\n'
        '    MIME_TYPE = "application/geo+json"\n'
        "def extract_geo():\n"
        '    GSHEET_NAME = "address-to-geocoded"\n',
        encoding="utf-8",
    )
    (extract_dir / "bt.py").write_text(
        "def extract(\n"
        '    file_id: str = "11xLy_kPTHvoqciUMy3SYA3DLCDIjkOGa",\n'
        '    file_name: str = "billionton_23_agri_download.csv",\n'
        '    mime_type: str = "text/csv",\n'
        "):\n"
        "    pass\n",
        encoding="utf-8",
    )
    (extract_dir / "deprecated_ext.py").write_text(
        'GSHEET_NAME = "Sampling_data_redacted"\n',
        encoding="utf-8",
    )

    (flows_dir / "active_flow.py").write_text(
        "from ca_biositing.pipeline.etl.extract import sheet_by_title, sheet_by_key\n"
        "from ca_biositing.pipeline.etl.extract.sheet_by_id import extract\n"
        "from ca_biositing.pipeline.etl.extract.infra import extract as infra_ext\n"
        "import ca_biositing.pipeline.etl.extract.bt\n"
        "# from ca_biositing.pipeline.etl.extract import deprecated_ext\n",
        encoding="utf-8",
    )

    discovery = discover_extractor_targets(
        extract_dir=extract_dir,
        flows_dir=flows_dir,
        include_unused=False,
    )

    by_id = {t.identifier: t for t in discovery.targets}
    assert set(by_id) == {
        "Static_resource_information",
        "1vHCpd14aa-Vc_WzWXxUlU6FxcI5IOR30Bi6v3Wjqon8",
        "13rwxml9JEC2BJOrZ7m5tRDj2zf-6tNRHEY0KvIauNOA",
        "Landfills.csv",
        "Pipelines.geojson",
        "address-to-geocoded",
        "11xLy_kPTHvoqciUMy3SYA3DLCDIjkOGa",
    }
    assert by_id["Landfills.csv"].mime_type == "text/csv"
    assert by_id["Pipelines.geojson"].mime_type == "application/geo+json"
    assert discovery.skipped_extractors == ["deprecated_ext.py"]

    all_discovery = discover_extractor_targets(
        extract_dir=extract_dir,
        flows_dir=flows_dir,
        include_unused=True,
    )
    assert "Sampling_data_redacted" in {t.identifier for t in all_discovery.targets}
    assert all_discovery.skipped_extractors == []


def test_find_active_extractor_stems_ignores_comments_and_docstrings(
    tmp_path: Path,
) -> None:
    """AST import inspection ignores comments, docstrings, and unrelated identifiers."""
    flows_dir = tmp_path / "flows"
    flows_dir.mkdir()
    (flows_dir / "sample_flow.py").write_text(
        '"""Flow referencing deprecated_one in docstring only."""\n'
        "# from ca_biositing.pipeline.etl.extract import commented_out\n"
        "resources = ['not_an_import']\n"
        "from ca_biositing.pipeline.etl.extract import real_one\n"
        "from ca_biositing.pipeline.etl.extract.real_two import extract\n",
        encoding="utf-8",
    )

    stems = _find_active_extractor_stems(flows_dir)
    assert stems == {"real_one", "real_two"}


def test_every_drive_extractor_in_repo_yields_targets() -> None:
    """Guard invariant: every repo extractor using Google Drive/Sheets yields >=1 target."""
    extract_dir = default_extract_dir()
    drive_helpers = {"create_extractor", "gsheet_to_df", "gdrive_to_df", "gspread"}

    for path in sorted(extract_dir.glob("*.py")):
        if path.name in {"__init__.py", "factory.py"}:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imported_names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    imported_names.add(alias.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    imported_names.add(alias.name.split(".", 1)[0])
        if imported_names & drive_helpers:
            targets = _extract_targets_from_file(path)
            assert targets, (
                f"{path.name} imports Google Drive/Sheets helpers ({imported_names & drive_helpers}) "
                "but yielded zero discovered targets — update gdrive_sharing_check.py!"
            )


def test_read_service_account_email_valid_and_malformed(tmp_path: Path) -> None:
    """read_service_account_email extracts email or fails loudly when malformed."""
    valid_path = tmp_path / "valid.json"
    valid_path.write_text(
        json.dumps({"client_email": "sa@biocirv-470318.iam.gserviceaccount.com"}),
        encoding="utf-8",
    )
    assert (
        read_service_account_email(valid_path)
        == "sa@biocirv-470318.iam.gserviceaccount.com"
    )

    missing_email = tmp_path / "missing.json"
    missing_email.write_text(json.dumps({"type": "service_account"}), encoding="utf-8")
    with pytest.raises(ValueError, match="client_email"):
        read_service_account_email(missing_email)


def test_check_file_by_id_distinguishes_403_404_from_transient_errors() -> None:
    """403/404 return False; 429/500 and unexpected errors propagate."""
    svc_404 = _make_mock_drive_service(
        pages=[[]],
        get_responses={"missing-id": _make_http_error(404, "Not Found")},
    )
    assert _check_file_by_id(svc_404, "missing-id") is False

    svc_403 = _make_mock_drive_service(
        pages=[[]],
        get_responses={"forbidden-id": _make_http_error(403, "Forbidden")},
    )
    assert _check_file_by_id(svc_403, "forbidden-id") is False

    svc_500 = _make_mock_drive_service(
        pages=[[]],
        get_responses={"server-err": _make_http_error(500, "Internal Error")},
    )
    with pytest.raises(HttpError):
        _check_file_by_id(svc_500, "server-err")


def test_verify_targets_visibility_all_accessible_with_pagination() -> None:
    """Visibility check passes across paginated Drive listings with corpora=allDrives."""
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

    # Confirm Shared Drives corpora flag was passed to files().list()
    first_call_kwargs = drive_service.files.return_value.list.call_args_list[0].kwargs
    assert first_call_kwargs["corpora"] == "allDrives"
    assert first_call_kwargs["supportsAllDrives"] is True
    assert first_call_kwargs["includeItemsFromAllDrives"] is True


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


def test_cli_exit_codes(tmp_path: Path, capsys: Any) -> None:
    """CLI exits 0 on dry-run/success, 1 on unshared files, and 2 on API/config errors."""
    cli = _load_script_module("scripts/check_gdrive_sharing.py", "check_gdrive_sharing_cli")

    creds_path = tmp_path / "creds.json"
    creds_path.write_text(
        json.dumps({"client_email": "sa@example.iam.gserviceaccount.com"}),
        encoding="utf-8",
    )

    extract_dir = tmp_path / "extract"
    extract_dir.mkdir()
    (extract_dir / "sample.py").write_text('GSHEET_NAME = "MySheet"\n', encoding="utf-8")

    assert cli.main(["--dry-run", "--extract-dir", str(extract_dir)]) == 0
    assert "MySheet" in capsys.readouterr().out

    assert (
        cli.main(
            [
                "--credentials",
                str(tmp_path / "nonexistent.json"),
                "--extract-dir",
                str(extract_dir),
            ]
        )
        == 2
    )
    assert "not found" in capsys.readouterr().err

    empty_service = _make_mock_drive_service(pages=[[]])
    with patch(
        "ca_biositing.pipeline.utils.gdrive_sharing_check.build_drive_service",
        return_value=empty_service,
    ):
        assert (
            cli.main(
                ["--credentials", str(creds_path), "--extract-dir", str(extract_dir)]
            )
            == 1
        )
    out = capsys.readouterr().out
    assert "sa@example.iam.gserviceaccount.com" in out
    assert "MySheet" in out

    # API error returns exit code 2 (not 1)
    with patch(
        "ca_biositing.pipeline.utils.gdrive_sharing_check.build_drive_service",
        side_effect=RuntimeError("API unreachable"),
    ):
        assert (
            cli.main(
                ["--credentials", str(creds_path), "--extract-dir", str(extract_dir)]
            )
            == 2
        )
    assert "API unreachable" in capsys.readouterr().err

    ok_service = _make_mock_drive_service(
        pages=[[{"id": "s1", "name": "MySheet", "mimeType": GOOGLE_SHEET_MIME}]]
    )
    result = check_gdrive_sharing(
        credentials_path=creds_path,
        extract_dir=extract_dir,
        drive_service=ok_service,
    )
    assert result.ok


def test_prefect_preflight_task_advisory_and_strict_modes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """verify_gdrive_sharing_task is advisory by default and raises in strict mode."""
    run_mod = _load_script_module(
        "resources/prefect/run_prefect_flow.py", "run_prefect_flow_test"
    )
    logger_mock = MagicMock()

    missing_result = verify_targets_visibility(
        targets=[
            DriveTarget(
                identifier="UnsharedSheet",
                kind="gsheet",
                lookup_by="name_or_id",
                mime_type=GOOGLE_SHEET_MIME,
                sources=("sample.py",),
            )
        ],
        drive_service=_make_mock_drive_service(pages=[[]]),
        client_email="sa@example.iam.gserviceaccount.com",
    )

    monkeypatch.delenv("GDRIVE_PREFLIGHT_STRICT", raising=False)
    with (
        patch.object(run_mod, "get_run_logger", return_value=logger_mock),
        patch(
            "ca_biositing.pipeline.utils.gdrive_sharing_check.check_gdrive_sharing",
            return_value=missing_result,
        ),
    ):
        # Advisory mode logs error and does not raise
        run_mod.verify_gdrive_sharing_task.fn()
        logger_mock.error.assert_called_once()

    # Missing credentials in advisory mode logs warning and returns cleanly
    logger_mock.reset_mock()
    with (
        patch.object(run_mod, "get_run_logger", return_value=logger_mock),
        patch(
            "ca_biositing.pipeline.utils.gdrive_sharing_check.check_gdrive_sharing",
            side_effect=FileNotFoundError("credentials.json not found"),
        ),
    ):
        run_mod.verify_gdrive_sharing_task.fn()
        logger_mock.warning.assert_called_once()

    # Strict mode raises RuntimeError when files are missing
    monkeypatch.setenv("GDRIVE_PREFLIGHT_STRICT", "1")
    with (
        patch.object(run_mod, "get_run_logger", return_value=logger_mock),
        patch(
            "ca_biositing.pipeline.utils.gdrive_sharing_check.check_gdrive_sharing",
            return_value=missing_result,
        ),
    ):
        with pytest.raises(RuntimeError, match="UnsharedSheet"):
            run_mod.verify_gdrive_sharing_task.fn()
