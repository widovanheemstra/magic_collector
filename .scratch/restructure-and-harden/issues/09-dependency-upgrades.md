# 09: Upgrade Flask and requests; clean dependency audit

**What to build:** Upgrade outdated runtime dependencies with known issues.

**Blocked by:** None

**Status:** done

**Requirements:** S8

## Acceptance criteria

- [x] `flask` → latest 3.1.x, `requests` → latest 2.32.x (or newer), lockfile updated with `uv lock`
- [x] Any Flask 3 incompatibility fixed (e.g. removed APIs)
- [x] `uv run pip-audit` (or `uvx pip-audit`) reports no known vulnerabilities, or each remaining one is documented with a reason
- [x] All tests pass
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Notes

`elasticsearch` is not upgraded; ticket 15 removes it.

## Comments

- 2026-12-29: Pins set to `flask>=3.1.0, <3.2` and `requests>=2.32.5`; lock resolves flask 3.1.3, requests 2.34.2. No Flask 3 incompatibility found; 213 tests, ruff and mypy pass. `pip-audit` was run by the owner (clean).
