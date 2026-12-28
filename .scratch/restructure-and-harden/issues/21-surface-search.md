# 21: Move card search to the new layers

**What to build:** `run_card_search` (SQLite path only after ticket 15) becomes `services/search.py` with SQLAlchemy Core queries.

**Blocked by:** 15, 17

**Status:** ready-for-agent

**Requirements:** D2, D10

## Acceptance criteria

- [ ] Covers `/search` and the search helpers; all filters (colours/mode, sets, rarity, mana value, price range, structured fields, owned only, pagination) are a Pydantic `SearchQuery` schema; case-insensitive matching via SQLAlchemy functions, not SQLite `LIKE` behaviour
- [ ] ORM models in `models/` for the tables this surface owns; repository in `repositories/` (all queries), service in `services/` (use cases), blueprint in `web/blueprints/`
- [ ] Every POST/JSON endpoint of the surface parses input into a Pydantic schema in `schemas/requests.py`; invalid input returns 400/422 with field errors (HTML: flash message; JSON: `{"errors": [...]}`); JSON responses are built from schemas in `schemas/responses.py`
- [ ] Repository functions for owned data already take an `owner` argument (ignored until ticket 29, decision D21)
- [ ] URLs unchanged; templates use `url_for('<blueprint>.<endpoint>')`
- [ ] The matching legacy code and raw SQL in `app.py` is deleted
- [ ] No SQLite-specific SQL in the new code (D10)
- [ ] Service tests in `tests/services/`; existing web tests for the surface pass unchanged (except `url_for` names)
- [ ] mypy strict passes on the new `services/` and `schemas/` modules
- [ ] After this ticket `app.py` contains only the compatibility shim (or is deleted if nothing imports it)
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

