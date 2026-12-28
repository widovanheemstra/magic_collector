# 16: Move settings (currency, theme, settings page, database stats) to the new layers

**What to build:** First and smallest surface: it proves the pattern (model → repository → service → schema → blueprint) that the other surfaces copy.

**Blocked by:** 12, 13

**Status:** ready-for-agent

**Requirements:** Spec §Architecture

## Acceptance criteria

- [ ] Covers: `get_setting`/`set_setting`, `/settings`, `/get_database_stats`, currency and theme; the GET routes `/set_currency/<c>` and `/set_theme/<t>` keep working until ticket 22 changes them
- [ ] ORM models in `models/` for the tables this surface owns; repository in `repositories/` (all queries), service in `services/` (use cases), blueprint in `web/blueprints/`
- [ ] Every POST/JSON endpoint of the surface parses input into a Pydantic schema in `schemas/requests.py`; invalid input returns 400/422 with field errors (HTML: flash message; JSON: `{"errors": [...]}`); JSON responses are built from schemas in `schemas/responses.py`
- [ ] Repository functions for owned data already take an `owner` argument (ignored until ticket 29, decision D21)
- [ ] URLs unchanged; templates use `url_for('<blueprint>.<endpoint>')`
- [ ] The matching legacy code and raw SQL in `app.py` is deleted
- [ ] No SQLite-specific SQL in the new code (D10)
- [ ] Service tests in `tests/services/`; existing web tests for the surface pass unchanged (except `url_for` names)
- [ ] mypy strict passes on the new `services/` and `schemas/` modules
- [ ] `docs/dev/adding-a-feature.md` written, using this surface as the worked example
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

