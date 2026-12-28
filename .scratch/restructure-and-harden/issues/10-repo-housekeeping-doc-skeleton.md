# 10: Repo housekeeping and documentation skeleton

**What to build:** Fix the agent docs, cut the upstream link, tidy stray files and create the documentation structure that later tickets fill in.

**Blocked by:** None

**Status:** ready-for-agent

**Requirements:** D1, D6, D7; Spec §Docs

## Acceptance criteria

- [ ] `Agents.md` renamed to `AGENTS.md` (git mv; case-only rename done in two steps on macOS); `CLAUDE.md` import still works; stale facts removed (line count, `main.py`)
- [ ] `upstream` remote removed from the local clone (`git remote remove upstream`) and README no longer suggests syncing with upstream
- [ ] `test_api.py` moved to `scripts/smoke_scryfall_api.py`; `example/` moved to `docs/design/`; `/theme-demo` only registered when debug is on
- [ ] Skeleton files with a short purpose line and headings: `CONTRIBUTING.md`, `SECURITY.md`, `CHANGELOG.md` (Keep a Changelog), `docs/user/{installation,configuration,running-locally,features,troubleshooting,accounts,hosting}.md`, `docs/dev/{architecture,adding-a-feature,database,validation,dependencies,testing,security,frontend,compliance}.md`
- [ ] `docs/dev/compliance.md` written in full: C1–C14 as a do/don't list; the terms summary is moved to `docs/compliance/scryfall-and-wizards-terms.md` and all links updated
- [ ] `AGENTS.md` links to the docs and states the compliance rules in short
- [ ] Markdown links are valid
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Notes

Detaching the GitHub fork from the fork network is a manual step for the owner (repository settings or GitHub Support); note it in the ticket comments.

## Comments

