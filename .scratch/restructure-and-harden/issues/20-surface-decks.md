# 20: Move decks and the deck builder to the new layers

**What to build:** Deck list, deck view/edit, drafts, deck cards, warnings, add-deck-to-collection, deck search APIs.

**Blocked by:** 18

**Status:** done

**Requirements:** Spec §Architecture

## Acceptance criteria

- [x] Covers: `/decks`, `/add_deck`, `/delete_deck`, `/delete_all_decks`, `/deck/<id>*`, `/deck/new`, `/api/deck/*`, `/api/deck_add_search`, `/api/deck_advanced_search`, `/update_deck`; uses `domain/decklist.py` and `domain/deck_rules.py`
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
