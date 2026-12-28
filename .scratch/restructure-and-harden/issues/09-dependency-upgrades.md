# 09: Upgrade Flask and requests; clean dependency audit

**What to build:** Upgrade outdated runtime dependencies with known issues.

**Blocked by:** None

**Status:** ready-for-agent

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

