# 16: Move settings (currency, theme, settings page, database stats) to the new layers

**What to build:** First and smallest surface: it proves the pattern (model → repository → service → schema → blueprint) that the other surfaces copy.

**Blocked by:** 12, 13

**Status:** done

**Requirements:** Spec §Architecture

## Acceptance criteria

- [x] Covers: `get_setting`/`set_setting`, `/settings`, `/get_database_stats`, currency and theme; the GET routes `/set_currency/<c>` and `/set_theme/<t>` keep working until ticket 22 changes them
- [x] ORM models in `models/` for the tables this surface owns; repository in `repositories/` (all queries), service in `services/` (use cases), blueprint in `web/blueprints/`
- [x] Every POST/JSON endpoint of the surface parses input into a Pydantic schema in `schemas/requests.py`; invalid input returns 400/422 with field errors (HTML: flash message; JSON: `{"errors": [...]}`); JSON responses are built from schemas in `schemas/responses.py`
- [x] Repository functions for owned data already take an `owner` argument (ignored until ticket 29, decision D21)
- [x] URLs unchanged; templates use `url_for('<blueprint>.<endpoint>')`
- [x] The matching legacy code and raw SQL in `app.py` is deleted
- [x] No SQLite-specific SQL in the new code (D10)
- [x] Service tests in `tests/services/`; existing web tests for the surface pass unchanged (except `url_for` names)
- [x] mypy strict passes on the new `services/` and `schemas/` modules
- [x] `docs/dev/adding-a-feature.md` written, using this surface as the worked example
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments
- Done. Layers: `models/setting.py` (maps `schema.settings`), `repositories/settings.py`, `services/preferences.py` and `services/database_stats.py`, `schemas/requests.py` (`CurrencyChoice`, `ThemeChoice`, `field_errors`) and `schemas/responses.py`, `web/blueprints/settings.py` (blueprint `settings`; its context processor injects `currency`, `currency_symbol`, `theme`). `/set_currency/<c>` and `/set_theme/<t>` stay GET (ticket 22 changes that). Behaviour change: an unknown currency or theme used to fall back silently to USD/light and was saved; now it is refused with a flashed error and nothing is stored (the base template shows flashed errors). No POST/JSON input exists on this surface, so the JSON `{"errors": [...]}` shape is provided (`ErrorsResponse`) and documented but first used by ticket 17+. `legacy.get_currency()` stays as a one-line wrapper because other surfaces still call it; it goes when they move. mypy strict covers `schemas/*`, `services/preferences` and `services/database_stats`.
- Review notes: `services/catalog_sync.py` and `a_prefix_backfill.py` still use raw cursor SQL (`INSERT OR REPLACE`, `sqlite3`); that is carried over from legacy and moves to repositories with tickets 17-18 (D10 applies then). The blueprint calls `db.get_session()` directly; routing it through a service is left to the next surface.
