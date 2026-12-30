# 01: Refuse another user's upload URL on binders

**What to build:** A binder tile URL that starts with `/uploads/` is accepted only when a binder or deck of the same user already has exactly that `image_url` (the row being edited counts). Any other `/uploads/` URL gets one fixed field error on `image_url`, the same whether the file exists or not, and nothing is written. This ticket adds the shared check and wires it into the binder routes; ticket 02 wires it into decks.

- New `services/tile_images.py` with `check_tile_url(session, url, *, owner)`: when `storage.uploads.is_upload_url(url)` is true and `repositories/tile_images.owner_uses_image(session, url, owner)` is false, raise `TileImageRefused`. Other URLs are not checked (`check_tile_image_url` in the schema stays as it is and runs first). Exact string match.
- `TileImageRefused(ServiceError)` carries field `image_url` and one fixed message (spec: "must be a Scryfall card image (https://cards.scryfall.io/...) or an image you uploaded: pick a card or upload an image instead"). It never names the file or says whether it exists.
- Callers: `services/collection.create_binder`, `update_binder`, `set_binder_image` (create and update forms, card picker). The `set_binder_image` call after `store()` writes an app-made URL and must skip the check through an internal path that user input cannot reach.
- `web/validation.py`: one helper per error shape. JSON routes answer HTTP 400 `{"errors": [{"field": "image_url", "message": ...}]}` like `json_errors`; binder HTML routes flash `Invalid image_url: ...` and redirect like `flash_invalid`.

Write the tests first (in `tests/web/test_tile_uploads.py` or `test_uploads.py`) and see them fail. If the problem does not show in a test, report that and do not fix it.

Spec: `../spec.md` (Acceptance check, problem 1).

**Blocked by:** None

**Status:** done

- [x] User B saving user A's upload URL on a binder (create, update, picker) gets the field error; B's row is unchanged; `GET` of the URL as B answers 404
- [x] A non-existent `/uploads/` URL gets exactly the same error text
- [x] Re-saving your own binder with its current upload URL succeeds and keeps the image
- [x] Your own upload copied to another of your binders is accepted and served
- [x] Scryfall URLs and an empty URL behave as before
- [x] The post-`store()` write is not checked, and no user route can use that bypass
- [x] `docs/dev/security.md`: owner-only acceptance rule (Uploads), "a tile URL may point only at your own uploads" (Ownership), `/uploads/` needs the owner check (CSP paragraph); AGENTS.md "Tile images": one sentence on the owner check
- [x] `test_ownership.py` and `test_accounts.py` keep passing; pytest --cov, ruff, mypy (baseline and strict) pass

## Comments

### 2026-12-30 — completed

- Red first: user B could save user A's upload URL on a new binder (`test_another_users_upload_is_refused_on_a_new_binder` failed before the fix). Problem 1 is confirmed.
- New `services/tile_images.py`: `check_tile_url` and `TileImageRefused` (field `image_url`, one fixed message). `collection.create_binder`, `update_binder` and `set_binder_image` check the URL before anything is written. The URL that `store()` returns is written through the new `collection.set_uploaded_binder_image`, which does not check it. Only the blueprint calls it, and only with that URL.
- `web/validation.py`: `flash_tile_refused` (used by the binder routes) and `json_tile_refused` (for ticket 02's JSON deck routes; not used yet).
- There is no separate binder picker route. The card picker fills the form's `image_url`, so the update test covers it.
- Tests: `tests/web/test_tile_uploads.py`. Two tests in `test_card_images.py` pasted an `/uploads/` URL that no row of the user had; they now seed a binder that already uses it.
- Docs: `docs/dev/security.md` (Ownership, Uploads, CSP), AGENTS.md "Tile images", `docs/user/features.md`.
- Full suite: 699 passed, 93.0 % coverage. Ruff and mypy (baseline and strict) are clean. `uv lock --check` was not run: the sandbox blocks the uv cache. No dependencies changed.
- Not checked: how the binder edit form looks with the error in a browser.
