# 07: ruff, mypy, pytest-cov and pre-commit

**What to build:** Add the developer safety nets. Do the formatting in one formatting-only commit so later diffs stay readable.

**Blocked by:** 01, 02, 03, 04, 05

**Status:** ready-for-agent

**Requirements:** Spec §Tooling; D19, D20

## Acceptance criteria

- [ ] Dev dependency group (via `uv add --dev`): `ruff`, `mypy`, `types-requests`, `pytest-cov`, `pre-commit`, `pip-audit`
- [ ] `requires-python = ">=3.13"` and `.python-version` stays 3.15 (D19)
- [ ] ruff config in `pyproject.toml`: rules `E,F,I,B,UP,S,SIM`; existing violations either fixed or listed in per-file ignores with a TODO ticket reference; `ruff format` applied in a separate commit
- [ ] mypy config: runs on the current modules without errors (lenient baseline: `ignore_missing_imports`, no strict yet); strict sections are added by later tickets for `domain/`, `services/`, `schemas/`
- [ ] pytest-cov configured; current coverage measured and set as `fail_under` (rounded down)
- [ ] `.pre-commit-config.yaml`: ruff, ruff-format, `uv lock --check`, end-of-file-fixer, trailing-whitespace, check-added-large-files, gitleaks
- [ ] `uv run pre-commit run --all-files` passes
- [ ] AGENTS.md commands section lists the new commands
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

