---
type: Decision
title: Enforce the AI attribution policy with a commit-msg hook
description: "A local commit-msg hook rejects AI-named Co-Authored-By/Signed-off-by trailers and validates Assisted-by shape, with an allowlist for name collisions."
tags: [pre-commit, ai-policy, git-hooks]
generated: { by: "copilot-cli:claude-opus-5-5", at: "2026-12-04T23:27:16Z" }
status: stable
governance: constraint
code_refs: [".pre-commit-hooks/**", .pre-commit-config.yaml, AI_POLICY.md, .github/workflows/pre-commit-hooks-tests.yml]
sources: ["https://github.com/uw-ssec/project-template/issues/48", "https://github.com/uw-ssec/project-template/pull/49"]
---

## Decision

`.pre-commit-hooks/check-ai-trailers.py` runs at the `commit-msg` stage and
enforces `AI_POLICY.md`: only humans may be co-authors or sign off, and AI
assistance is credited with `Assisted-by: <harness>:<model>`.

`default_install_hook_types: [pre-commit, commit-msg]` in
`.pre-commit-config.yaml` makes `pixi run pre-commit-install` wire up both
stages. Ported from uw-ssec/project-template#49.

## Why these trade-offs

- **Heuristic name list, not exhaustive detection.** `AI_PATTERNS` is a short
  substring list meant to be extended. It catches the defaults coding agents
  actually emit.
- **An allowlist, not `--no-verify`.** "Claude" is also a human given name, so
  the heuristic has real false positives.
  `.pre-commit-hooks/ai-trailer-allowlist.txt` exempts a specific trailer value
  and keeps the hook on for everything else; `--no-verify` disables every hook.
- **`Assisted-by` is validated but never required.** An unassisted commit has
  nothing to disclose.

## Non-obvious: `pre-commit-all` cannot test the hook

`pre-commit run --all-files` only runs `pre-commit`-stage hooks, so the
`commit-msg` hook never executes there and `pixi run pre-commit-all` would
report green over a broken script. The stdlib `unittest` suite runs in CI via
`.github/workflows/pre-commit-hooks-tests.yml` whenever `.pre-commit-hooks/`
changes, or locally with
`pixi run python -m unittest discover -s .pre-commit-hooks/tests`.

When writing tests for the pattern list, make each fixture depend on exactly one
pattern; a fixture matching two patterns hides the removal of either.

# Related Concepts
- [AI-assisted contributions: disclose, own, and credit with Assisted-by (never Co-Authored-By)](ai-contribution-policy.md): Enforces this policy at commit time
