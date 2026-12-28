# 17: Move sets, set cards and card detail to the new layers

**What to build:** Sets list, cards of a set, card detail (incl. history tables), fetch/refresh routes and add-set-to-collection.

**Blocked by:** 14, 16

**Status:** ready-for-agent

**Requirements:** Spec §Architecture

## Acceptance criteria

- [ ] Covers: `/`, `/sets`, `/cards/<set>`, `/card/<id>`, `/fetch_sets`, `/fetch_cards/<set>`, `/refresh_card/<id>`, `/add_set_to_collection/<set>`, `/api/card_by_name`, `/api/card_names`; models for `sets`, `cards`, `card_keywords`, legality and price history; JSON columns use the SQLAlchemy `JSON` type
- [ ] ORM models in `models/` for the tables this surface owns; repository in `repositories/` (all queries), service in `services/` (use cases), blueprint in `web/blueprints/`
- [ ] Every POST/JSON endpoint of the surface parses input into a Pydantic schema in `schemas/requests.py`; invalid input returns 400/422 with field errors (HTML: flash message; JSON: `{"errors": [...]}`); JSON responses are built from schemas in `schemas/responses.py`
- [ ] Repository functions for owned data already take an `owner` argument (ignored until ticket 29, decision D21)
- [ ] URLs unchanged; templates use `url_for('<blueprint>.<endpoint>')`
- [ ] The matching legacy code and raw SQL in `app.py` is deleted
- [ ] No SQLite-specific SQL in the new code (D10)
- [ ] Service tests in `tests/services/`; existing web tests for the surface pass unchanged (except `url_for` names)
- [ ] mypy strict passes on the new `services/` and `schemas/` modules
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

