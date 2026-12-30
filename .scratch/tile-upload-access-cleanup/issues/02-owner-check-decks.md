# 02: Refuse another user's upload URL on decks

**What to build:** The owner check from ticket 01 on every deck route that takes a user-supplied tile URL: `services/decks.save_form` (`/update_deck`, both header-only and with card lists) and `save_draft` (`/api/deck/save_draft`). Errors use the helpers from 01 (JSON 400 with the `image_url` field error, or the HTML flash shape the route already uses). When the check fails, nothing is written. `set_uploaded_cover` writes an app-made URL and does not check.

Write the tests first and see them fail.

Spec: `../spec.md` (Acceptance check, problem 1).

**Blocked by:** 01

**Status:** done

- [x] User B saving user A's upload URL on a deck via `/update_deck` (header-only and full) and `/api/deck/save_draft` gets the field error; B's deck is unchanged; `GET` of the URL as B answers 404
- [x] A non-existent `/uploads/` URL gets exactly the same error text
- [x] Re-saving your own deck with its current upload URL succeeds and keeps the image
- [x] Your own binder upload used as a deck cover (and the other way around) is accepted and served
- [x] Scryfall URLs and an empty URL behave as before
- [x] `set_uploaded_cover` is not checked, and no user route can use that bypass
- [x] Docs from 01 still accurate for decks
- [x] pytest --cov, ruff, mypy (baseline and strict) pass

## Comments

### 2026-12-30 — completed

- Red first: user B could save user A's upload URL as B's deck cover through `/update_deck` (header-only). Confirmed in a test.
- `decks.save_form` and `decks.save_draft` call `tile_images.check_tile_url` before any write. The blueprint answers `TileImageRefused` with `json_tile_refused`: HTTP 400 `{"errors": [{"field": "image_url", ...}]}`. This includes `/update_deck`, which the deck builder posts with `fetch`, so it is a JSON route. `set_uploaded_cover` writes the URL that `store()` made and stays unchecked.
- Tests in `tests/web/test_tile_uploads.py`: header-only and full saves, a new deck, the draft route, a made-up URL with the same error, re-saving your own cover, an upload moved between your binders and decks, and Scryfall and empty URLs.
- Docs: the "binders only" wording from ticket 01 now covers decks too (security.md, AGENTS.md); troubleshooting.md mentions that another user's upload URL is refused.
