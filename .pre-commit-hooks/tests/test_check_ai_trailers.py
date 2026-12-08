"""Tests for the check-ai-trailers commit-msg hook."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

HOOK_PATH = Path(__file__).resolve().parent.parent / "check-ai-trailers.py"

_spec = importlib.util.spec_from_file_location("check_ai_trailers", HOOK_PATH)
assert _spec is not None and _spec.loader is not None
check_ai_trailers = importlib.util.module_from_spec(_spec)
sys.modules["check_ai_trailers"] = check_ai_trailers
_spec.loader.exec_module(check_ai_trailers)

check_message = check_ai_trailers.check_message
load_allowlist = check_ai_trailers.load_allowlist


def message(*trailers: str) -> str:
    body = "feat(scope): do a thing\n\nSome explanation of why.\n"
    if trailers:
        body += "\n" + "\n".join(trailers) + "\n"
    return body


class CoAuthoredByTests(unittest.TestCase):
    def test_rejects_claude_as_co_author(self) -> None:
        problems = check_message(
            message("Co-Authored-By: Claude <noreply@anthropic.com>")
        )
        self.assertEqual(len(problems), 1)
        self.assertIn("Co-Authored-By", problems[0])

    def test_rejects_copilot_as_co_author(self) -> None:
        problems = check_message(
            message(
                "Co-authored-by: Copilot <223556219+Copilot@users.noreply.github.com>"
            )
        )
        self.assertEqual(len(problems), 1)

    def test_rejects_model_name_as_co_author(self) -> None:
        problems = check_message(message("Co-Authored-By: gpt-5-codex <bot@openai.com>"))
        self.assertEqual(len(problems), 1)

    def test_matches_on_the_name_when_the_address_is_neutral(self) -> None:
        problems = check_message(message("Co-Authored-By: Claude <bot@example.com>"))
        self.assertEqual(len(problems), 1)

    def test_matches_on_the_address_when_the_name_is_neutral(self) -> None:
        problems = check_message(message("Co-Authored-By: Assistant <bot@openai.com>"))
        self.assertEqual(len(problems), 1)

    def test_error_points_at_the_policy_and_the_trailer(self) -> None:
        problems = check_message(
            message("Co-Authored-By: Claude <noreply@anthropic.com>")
        )
        joined = "\n".join(problems)
        self.assertIn("Assisted-by:", joined)
        self.assertIn("AI_POLICY.md", joined)

    def test_accepts_a_human_co_author(self) -> None:
        self.assertEqual(
            check_message(message("Co-Authored-By: Ada Lovelace <ada@example.org>")),
            [],
        )

    def test_accepts_several_human_co_authors(self) -> None:
        self.assertEqual(
            check_message(
                message(
                    "Co-Authored-By: Ada Lovelace <ada@example.org>",
                    "Co-Authored-By: Grace Hopper <grace@example.org>",
                )
            ),
            [],
        )


class SignedOffByTests(unittest.TestCase):
    def test_rejects_an_ai_sign_off(self) -> None:
        problems = check_message(
            message("Signed-off-by: Claude <noreply@anthropic.com>")
        )
        self.assertEqual(len(problems), 1)
        self.assertIn("Signed-off-by", problems[0])

    def test_accepts_a_human_sign_off(self) -> None:
        self.assertEqual(
            check_message(message("Signed-off-by: Ada Lovelace <ada@example.org>")),
            [],
        )


class AssistedByTests(unittest.TestCase):
    def test_accepts_a_well_formed_trailer(self) -> None:
        self.assertEqual(
            check_message(message("Assisted-by: claude-code:claude-fable-5-1")),
            [],
        )

    def test_accepts_trailing_analysis_tools(self) -> None:
        self.assertEqual(
            check_message(message("Assisted-by: codex-cli:gpt-5.3-codex mypy")),
            [],
        )

    def test_rejects_a_missing_model(self) -> None:
        problems = check_message(message("Assisted-by: claude-code"))
        self.assertEqual(len(problems), 1)
        self.assertIn("Assisted-by", problems[0])

    def test_rejects_an_uppercase_harness(self) -> None:
        self.assertEqual(
            len(check_message(message("Assisted-by: Claude-Code:claude-fable-5-1"))), 1
        )

    def test_rejects_a_space_between_harness_and_model(self) -> None:
        self.assertEqual(
            len(check_message(message("Assisted-by: claude-code claude-fable-5-1"))), 1
        )

    def test_rejects_an_empty_model(self) -> None:
        self.assertEqual(len(check_message(message("Assisted-by: claude-code:"))), 1)

    def test_does_not_require_the_trailer(self) -> None:
        self.assertEqual(check_message(message()), [])


class MessageParsingTests(unittest.TestCase):
    def test_ignores_commented_out_trailers(self) -> None:
        text = (
            "feat(scope): do a thing\n"
            "\n"
            "# Co-Authored-By: Claude <noreply@anthropic.com>\n"
        )
        self.assertEqual(check_message(text), [])

    def test_ignores_the_diff_below_the_scissors_line(self) -> None:
        text = (
            "feat(scope): do a thing\n"
            "\n"
            "# ------------------------ >8 ------------------------\n"
            "diff --git a/x b/x\n"
            "+Co-Authored-By: Claude <noreply@anthropic.com>\n"
        )
        self.assertEqual(check_message(text), [])

    def test_reports_every_offending_trailer(self) -> None:
        problems = check_message(
            message(
                "Co-Authored-By: Claude <noreply@anthropic.com>",
                "Signed-off-by: Copilot <copilot@users.noreply.github.com>",
            )
        )
        self.assertEqual(len(problems), 2)


class AllowlistTests(unittest.TestCase):
    def test_allowlisted_trailer_value_passes(self) -> None:
        self.assertEqual(
            check_message(
                message("Co-Authored-By: Claude Monet <claude@example.org>"),
                allowlist=("Claude Monet <claude@example.org>",),
            ),
            [],
        )

    def test_allowlist_matching_ignores_case(self) -> None:
        self.assertEqual(
            check_message(
                message("Co-Authored-By: Claude Monet <Claude@example.org>"),
                allowlist=("claude monet <claude@example.org>",),
            ),
            [],
        )

    def test_allowlist_does_not_exempt_other_trailers(self) -> None:
        problems = check_message(
            message("Co-Authored-By: Claude <noreply@anthropic.com>"),
            allowlist=("Claude Monet <claude@example.org>",),
        )
        self.assertEqual(len(problems), 1)

    def test_load_allowlist_skips_comments_and_blank_lines(self) -> None:
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "allowlist.txt"
            path.write_text(
                "# a comment\n\nClaude Monet <claude@example.org>\n",
                encoding="utf-8",
            )
            self.assertEqual(
                load_allowlist(path), ["Claude Monet <claude@example.org>"]
            )

    def test_load_allowlist_tolerates_a_missing_file(self) -> None:
        self.assertEqual(load_allowlist(Path("does-not-exist.txt")), [])


if __name__ == "__main__":
    unittest.main()
