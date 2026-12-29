# 09: Upgrade Flask and requests; clean dependency audit

**What to build:** Upgrade outdated runtime dependencies with known issues.

**Blocked by:** None

**Status:** blocked-on-network

**Requirements:** S8

## Acceptance criteria

- [ ] `flask` → latest 3.1.x, `requests` → latest 2.32.x (or newer), lockfile updated with `uv lock`
- [ ] Any Flask 3 incompatibility fixed (e.g. removed APIs)
- [ ] `uv run pip-audit` (or `uvx pip-audit`) reports no known vulnerabilities, or each remaining one is documented with a reason
- [ ] All tests pass
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Notes

`elasticsearch` is not upgraded; ticket 15 removes it.

## Comments

- 2026-12-29: NOT done. The agent sandbox could not reach PyPI (TLS error `OSStatus -26276` from uv), so `uv lock` failed. Owner: in `pyproject.toml` change `flask==2.3.3` to `flask>=3.1.0,<3.2` and `requests==2.31.0` to `requests>=2.32.5`, run `uv lock --upgrade-package flask --upgrade-package requests`, fix any Flask 3 break, run `uv run pytest` and `uv run pip-audit`. Ticket 08 CI (`uv sync --locked`, `pip-audit`) depends on this.
