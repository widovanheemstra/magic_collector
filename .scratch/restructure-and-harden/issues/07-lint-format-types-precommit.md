# 07: ruff, mypy, pytest-cov and pre-commit

**What to build:** Add the developer safety nets. Do the formatting in one formatting-only commit so later diffs stay readable.

**Blocked by:** 01, 02, 03, 04, 05

**Status:** done

**Requirements:** Spec §Tooling; D19, D20

## Acceptance criteria

- [x] Dev dependency group (via `uv add --dev`): `ruff`, `mypy`, `types-requests`, `pytest-cov`, `pre-commit`, `pip-audit`
- [x] `requires-python = ">=3.13"` and `.python-version` stays 3.15 (D19)
- [x] ruff config in `pyproject.toml`: rules `E,F,I,B,UP,S,SIM`; existing violations either fixed or listed in per-file ignores with a TODO ticket reference; `ruff format` applied in a separate commit
- [x] mypy config: runs on the current modules without errors (lenient baseline: `ignore_missing_imports`, no strict yet); strict sections are added by later tickets for `domain/`, `services/`, `schemas/`
- [x] pytest-cov configured; current coverage measured and set as `fail_under` (rounded down)
- [x] `.pre-commit-config.yaml`: ruff, ruff-format, `uv lock --check`, end-of-file-fixer, trailing-whitespace, check-added-large-files, gitleaks
- [x] `uv run pre-commit run --all-files` passes
- [x] AGENTS.md commands section lists the new commands
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

Status line corrected (2026-12-29): the work landed in 7dcfd2f and b021adb (formatting-only commit) and the spec table already said done; only this file was never updated. Re-verified today: all dev tools in the dev group, requires-python >=3.13 with .python-version 3.15, ruff E,F,I,B,UP,S,SIM (+D on domain), fail_under = 79 (now 92.6%), and uv run pre-commit run --all-files passes every hook (mypy baseline and strict hooks were added later).
