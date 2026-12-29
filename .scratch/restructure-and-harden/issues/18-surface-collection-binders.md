# 18: Move collection, binders and bulk add to the new layers

**What to build:** Collection pool (ADR 0001), binders as views, quantities, price update, bulk add and make-deck-from-binder.

**Blocked by:** 17

**Status:** done

**Requirements:** ADR 0001; Spec §Architecture

## Acceptance criteria

- [x] Covers: `/collection`, `/collection/<id>`, `/collection/<id>/make_deck`, `/collection_groups*`, `/add_to_collection`, `/update_collection_quantity`, `/clear_collection`, `/update_collection_prices`, `/bulk_add`, `/api/resolve_cards`; all foil/non-foil and timestamp rules live in the collection service; multi-step writes run in one `unit_of_work()`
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
