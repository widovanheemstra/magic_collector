# 08: GitHub Actions CI, Dependabot and PR template

**What to build:** Run all checks on every push and pull request.

**Blocked by:** 07, 09

**Status:** done

**Requirements:** Spec §Tooling

## Acceptance criteria

- [x] `.github/workflows/ci.yml` uses `astral-sh/setup-uv`, Python 3.13 and 3.15 matrix, and Node (for the JS tests); steps: `uv sync --locked`, `ruff check`, `ruff format --check`, `mypy`, `pytest` (with coverage), `pip-audit`, gitleaks, Markdown link check
- [x] Actions are pinned to a full commit SHA
- [x] `.github/dependabot.yml`: `uv` and `github-actions` ecosystems, weekly
- [x] `.github/pull_request_template.md` with checkboxes: tests, lint/types, migration (if schema changed), docs updated, complies with C1–C14
- [x] CI passes on the branch
- [x] Ticket comment lists the GitHub settings for the owner to apply by hand (ready-for-human part): protect `master` (PR required, CI required, no force-push)
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

- 2026-12-29: Workflow, Dependabot and PR template written; actions pinned to SHAs (checkout v7.0.1, setup-uv v10.4.2, setup-node v7.2.0, gitleaks-action v3.0.0, lychee-action v2.9.0). "CI passes on the branch" is not verified: it needs a push, and `pip-audit`/`uv sync --locked` need ticket 09 first.
- Owner, GitHub settings to apply by hand: protect `master` (Settings → Branches → rule for `master`): require a pull request, require the `checks (3.13)`, `checks (3.15)`, `gitleaks` and `links` status checks, block force pushes, block deletion.

- 2026-12-29: CI green (all jobs). Owner confirmed: master ruleset applied, `upstream` remote removed, fork detached, lock updated for certifi and python-dotenv.
