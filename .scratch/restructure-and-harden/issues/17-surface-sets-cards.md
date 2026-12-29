# 17: Move sets, set cards and card detail to the new layers

**What to build:** Sets list, cards of a set, card detail (incl. history tables), fetch/refresh routes and add-set-to-collection.

**Blocked by:** 14, 16

**Status:** done

**Requirements:** Spec §Architecture

## Acceptance criteria

- [x] Covers: `/`, `/sets`, `/cards/<set>`, `/card/<id>`, `/fetch_sets`, `/fetch_cards/<set>`, `/refresh_card/<id>`, `/add_set_to_collection/<set>`, `/api/card_by_name`, `/api/card_names`; models for `sets`, `cards`, `card_keywords`, legality and price history; JSON columns use the SQLAlchemy `JSON` type
- [x] ORM models in `models/` for the tables this surface owns; repository in `repositories/` (all queries), service in `services/` (use cases), blueprint in `web/blueprints/`
- [x] Every POST/JSON endpoint of the surface parses input into a Pydantic schema in `schemas/requests.py`; invalid input returns 400/422 with field errors (HTML: flash message; JSON: `{"errors": [...]}`); JSON responses are built from schemas in `schemas/responses.py`
- [x] Repository functions for owned data already take an `owner` argument (ignored until ticket 29, decision D21)
- [x] URLs unchanged; templates use `url_for('<blueprint>.<endpoint>')`
- [x] The matching legacy code and raw SQL in `app.py` is deleted
- [x] No SQLite-specific SQL in the new code (D10)
- [x] Service tests in `tests/services/`; existing web tests for the surface pass unchanged (except `url_for` names)
- [x] mypy strict passes on the new `services/` and `schemas/` modules
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

Deviation: JSON columns use `schema.JsonText` (a `TypeDecorator` over `TEXT`) instead of `sqlalchemy.JSON`. It reads and writes the same JSON text, so no table rebuild or migration is needed. See `docs/dev/architecture.md`.
