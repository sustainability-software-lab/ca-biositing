#!/usr/bin/env python3
"""Preflight CLI to verify Google Drive sharing for all pipeline extractors.

Usage:
    pixi run -e etl python scripts/check_gdrive_sharing.py
    pixi run -e etl python scripts/check_gdrive_sharing.py --credentials path/to/credentials.json
    pixi run -e etl python scripts/check_gdrive_sharing.py --dry-run
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ca_biositing.pipeline.utils.gdrive_sharing_check import (
    check_gdrive_sharing,
    discover_extractor_targets,
    format_report,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description=(
            "Verify that all Google Sheets and Drive files referenced by "
            "pipeline extractors are shared with the target service account."
        )
    )
    parser.add_argument(
        "--credentials",
        type=Path,
        default=None,
        help=(
            "Path to the Google service account credentials JSON file "
            "(defaults to $CREDENTIALS_PATH or ./credentials.json)."
        ),
    )
    parser.add_argument(
        "--extract-dir",
        type=Path,
        default=None,
        help="Override path to the pipeline etl/extract directory.",
    )
    parser.add_argument(
        "--flows-dir",
        type=Path,
        default=None,
        help="Override path to the pipeline flows directory.",
    )
    parser.add_argument(
        "--include-unused",
        action="store_true",
        help="Also check extractors not referenced by any active Prefect flow.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="List discovered Drive/Sheet targets without calling Google Drive APIs.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint.

    Exit codes:
        0: All targets are accessible (or ``--dry-run`` succeeded).
        1: One or more required Google Sheets / Drive files are unshared.
        2: Configuration, credentials, or Google API error.
    """
    args = parse_args(argv)

    if args.dry_run:
        discovery = discover_extractor_targets(
            extract_dir=args.extract_dir,
            flows_dir=args.flows_dir,
            include_unused=args.include_unused,
        )
        print(f"Discovered {len(discovery.targets)} Google Drive/Sheet target(s):")
        for target in discovery.targets:
            kind_tag = "Google Sheet" if target.kind == "gsheet" else "Drive File"
            mime_note = (
                f" [{target.mime_type}]"
                if target.kind == "gdrive_file" and target.mime_type
                else ""
            )
            sources = ", ".join(target.sources)
            print(f"  - [{kind_tag}] {target.label()}{mime_note} ({sources})")
        if discovery.skipped_extractors:
            print(
                "\nSkipped unused extractor(s): "
                + ", ".join(discovery.skipped_extractors)
            )
        return 0

    try:
        result = check_gdrive_sharing(
            credentials_path=args.credentials,
            extract_dir=args.extract_dir,
            flows_dir=args.flows_dir,
            include_unused=args.include_unused,
        )
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    print(format_report(result))
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
