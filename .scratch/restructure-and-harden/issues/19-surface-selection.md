# 19: Move selection mode endpoints to the new layers

**What to build:** The `/api/selection/*` endpoints (options, collection preview/add/delete, binder, deck, export).

**Blocked by:** 18

**Status:** done

**Requirements:** Spec §Architecture

## Acceptance criteria

- [x] Covers all `/api/selection/*` routes; card-id lists validated by a schema (max length, UUID format)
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


## Deviation

Card ids are validated with the pattern `^[A-Za-z0-9_-]{1,64}$` (max 1000 per request), not strictly as UUIDs: test fixtures use readable ids. See `docs/dev/architecture.md`.
