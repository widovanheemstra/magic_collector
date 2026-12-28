# 08: GitHub Actions CI, Dependabot and PR template

**What to build:** Run all checks on every push and pull request.

**Blocked by:** 07, 09

**Status:** ready-for-agent

**Requirements:** Spec §Tooling

## Acceptance criteria

- [ ] `.github/workflows/ci.yml` uses `astral-sh/setup-uv`, Python 3.13 and 3.15 matrix, and Node (for the JS tests); steps: `uv sync --locked`, `ruff check`, `ruff format --check`, `mypy`, `pytest` (with coverage), `pip-audit`, gitleaks, Markdown link check
- [ ] Actions are pinned to a full commit SHA
- [ ] `.github/dependabot.yml`: `uv` and `github-actions` ecosystems, weekly
- [ ] `.github/pull_request_template.md` with checkboxes: tests, lint/types, migration (if schema changed), docs updated, complies with C1–C14
- [ ] CI passes on the branch
- [ ] Ticket comment lists the GitHub settings for the owner to apply by hand (ready-for-human part): protect `master` (PR required, CI required, no force-push)
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

