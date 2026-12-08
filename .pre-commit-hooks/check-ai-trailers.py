#!/usr/bin/env python3
"""Enforce this repository's AI attribution policy on a commit message.

`AI_POLICY.md` allows only humans to be named as co-authors or to sign off on a
commit, and credits AI assistance with a kernel-style `Assisted-by:` trailer.
This `commit-msg` hook rejects `Co-Authored-By:` and `Signed-off-by:` trailers
that name an AI tool or model, and checks the shape of an `Assisted-by:` trailer
when one is present. It never requires an `Assisted-by:` trailer: an unassisted
commit has nothing to disclose.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Iterable, Sequence

DEFAULT_ALLOWLIST = Path(__file__).resolve().parent / "ai-trailer-allowlist.txt"

POLICY_FILE = "AI_POLICY.md"

# Substrings that mark a trailer value as an AI tool or model rather than a
# person. Matched case-insensitively against the whole value (name and address).
# This is a heuristic, not a complete list -- extend it as new tools appear, and
# use ai-trailer-allowlist.txt to exempt a human it misfires on.
AI_PATTERNS = (
    "anthropic",
    "claude",
    "codeium",
    "codex",
    "copilot",
    "cursor",
    "devin",
    "gemini",
    "gpt",
    "llama",
    "openai",
    "opencode",
    "windsurf",
)

HUMAN_ONLY_TRAILERS = ("Co-Authored-By", "Signed-off-by")

# `<harness>:<model>` as one token -- a lowercase hyphenated harness slug, a
# colon, a non-empty model id -- optionally followed by analysis tool names.
ASSISTED_BY_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*:\S+(?: \S+)*$")

SCISSORS = "------------------------ >8 ------------------------"


def load_allowlist(path: Path) -> list[str]:
    """Read exempt trailer values, ignoring comments and blank lines."""
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return []
    entries = []
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            entries.append(stripped)
    return entries


def strip_noise(text: str) -> list[str]:
    """Drop comment lines and everything below git's scissors line."""
    lines = []
    for line in text.splitlines():
        if SCISSORS in line:
            break
        if line.lstrip().startswith("#"):
            continue
        lines.append(line)
    return lines


def looks_like_ai(value: str) -> bool:
    lowered = value.lower()
    return any(pattern in lowered for pattern in AI_PATTERNS)


def check_message(text: str, allowlist: Iterable[str] = ()) -> list[str]:
    """Return a list of policy problems found in a commit message."""
    exempt = {entry.strip().lower() for entry in allowlist}
    problems = []

    for line in strip_noise(text):
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()
        if not value:
            continue

        for trailer in HUMAN_ONLY_TRAILERS:
            if key.lower() != trailer.lower():
                continue
            if value.lower() in exempt or not looks_like_ai(value):
                continue
            problems.append(
                f"{trailer} names what looks like an AI tool or model:\n"
                f"    {line.strip()}\n"
                f"  Only humans can be named as co-authors or sign off on a "
                f"commit. Credit AI assistance with a trailer instead:\n"
                f"    Assisted-by: <harness>:<model>\n"
                f"  If this is a human, add the trailer value to "
                f"{DEFAULT_ALLOWLIST.name}.\n"
                f"  See {POLICY_FILE}."
            )

        if key.lower() == "assisted-by" and not ASSISTED_BY_RE.match(value):
            problems.append(
                f"Assisted-by is not in <harness>:<model> form:\n"
                f"    {line.strip()}\n"
                f"  The harness is a lowercase, hyphenated slug and the model "
                f"follows a colon, with no space between them. Specialized "
                f"analysis tools may follow the model:\n"
                f"    Assisted-by: claude-code:claude-fable-5-1\n"
                f"    Assisted-by: codex-cli:gpt-5.3-codex mypy\n"
                f"  See {POLICY_FILE}."
            )

    return problems


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filenames", nargs="*", help="commit message file(s)")
    parser.add_argument(
        "--allowlist",
        type=Path,
        default=DEFAULT_ALLOWLIST,
        help="file of trailer values exempt from the AI name check",
    )
    args = parser.parse_args(argv)

    allowlist = load_allowlist(args.allowlist)
    failed = False

    for filename in args.filenames:
        try:
            text = Path(filename).read_text(encoding="utf-8")
        except OSError as error:
            print(f"check-ai-trailers: cannot read {filename}: {error}")
            failed = True
            continue

        problems = check_message(text, allowlist)
        for problem in problems:
            print(f"check-ai-trailers: {problem}\n")
        failed = failed or bool(problems)

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
