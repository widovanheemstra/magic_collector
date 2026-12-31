# Spec: Tile uploads — owner-only reuse and file cleanup

Status: draft (from `problem.md`; both problems confirmed by reading the code, not yet by a test)
Branch: feature/tile-upload-access-cleanup

## Problem Statement

Binder and deck tiles can use an uploaded image (`/uploads/<kind>/<name>`). Two things are wrong.

1. **Another user's upload can be claimed.** `schemas.requests.check_tile_image_url` accepts every path on this site. User B can save user A's `/uploads/...` URL as the tile URL of B's own binder or deck. After that, `repositories/tile_images.owner_uses_image` finds a row of B with that URL, and `/uploads/...` serves A's file to B. The file names hold 16 random hex characters, so B must first learn the URL (a shared link or screenshot, for example). The rule "an upload is private" is still broken.
2. **Old files stay on disk.** `storage/uploads.delete_image` is never called. When a user deletes a binder or deck, or replaces an upload with a URL or a picked card, the file stays in `UPLOAD_DIR`. The only cleanup is in `save_image`: a new upload deletes every earlier file with the same `binder-<id>-` / `deck-<id>-` prefix. It does not check whether another row still uses one of those files.

## Solution

- A tile URL that starts with `/uploads/` is accepted only when a binder or deck **of the same user** already has exactly that `image_url`. The row being edited counts, so an edit form that sends the current upload URL again still works. Any other `/uploads/` URL gets one field error on `image_url`. The error is the same whether the file exists or not. The check is in the service layer, because the schema does not know the owner and has no database access.
- A service that removes or replaces an upload URL in a row returns the **released** upload URLs. A URL is released when, after the change, no row of any user uses it. The blueprint deletes those files through `web/uploads.py` → `storage/uploads.delete_image` **after** the unit of work has committed. When the database change fails, no file is deleted.
- `save_image` stops deleting earlier files by prefix. The service handles the old file as a released URL, like every other replacement.

## User Stories

1. As a user, I want my uploaded tile image to be visible only to me, so that another user cannot get it by copying its URL.
2. As a user, I want to save an edit form that still contains my current upload URL, so that renaming a binder or deck does not fail or drop its image.
3. As a user, I want to use one of my own uploads on another of my binders or decks, so that the image stays shared between them.
4. As a user who pastes an `/uploads/` URL that is not mine, I want the same error as for a URL that does not exist, so that the error does not show whether the file exists.
5. As a host, I want the image file removed from disk when its binder or deck is deleted, so that `UPLOAD_DIR` does not keep growing.
6. As a host, I want the old file removed when a user replaces an upload with another upload, a URL, a picked card, or no image.
7. As a user who shares one upload between two of my tiles, I want the file kept as long as one of them still uses it.
8. As a host, I want a failed save or delete to leave the files alone, so that a rollback never leaves a row pointing at a missing file.

## Implementation Decisions

### Acceptance check (problem 1)

- `check_tile_image_url` in the schema stays as it is (the host check for the CSP). The new owner check runs after it.
- A new service module, `services/tile_images.py`, has:
  - `check_tile_url(session, url, *, owner)`: if `storage.uploads.is_upload_url(url)` is true and `repositories/tile_images.owner_uses_image(session, url, owner)` is false, it raises `TileImageRefused`. Other URLs are not checked. The match is an exact string match. The serving route rebuilds the URL from the decoded path, so a percent-encoded variant or a query string cannot get past it.
  - `released_uploads(session, urls)`: keeps the upload URLs from `urls` that no binder or deck of any user uses after a flush. This is a new repository lookup, `image_in_use(session, url)`, across all owners on purpose (documented like the prefix lookups). It also protects rows that were shared between users before this fix.
- `TileImageRefused(ServiceError)` records the field `image_url` and one fixed message, for example: "must be a Scryfall card image (https://cards.scryfall.io/...) or an image you uploaded: pick a card or upload an image instead". It never names the file and never says whether the file exists.
- Callers that check the URL before they write it:
  - `services/collection.create_binder`, `update_binder`, `set_binder_image` (binder create and update forms, the card picker).
  - `services/decks.save_form` (`/update_deck`, both header-only and with card lists) and `save_draft` (`/api/deck/save_draft`).
  - `set_uploaded_cover` and the second `set_binder_image` call after `store()` do not check. They write a URL that the app has just made for this row. They pass an internal flag or call the repository directly. They must not open a gap for user input.
- Blueprints show the error the same way as a schema field error. JSON routes return HTTP 400 `{"errors": [{"field": "image_url", "message": ...}]}`, like `json_errors`. The binder HTML routes flash `Invalid image_url: ...` and redirect, like `flash_invalid`. Add a small helper in `web/validation.py` for each of the two shapes. When the check fails, nothing is written: no row, no file.

### Cleanup (problem 2)

- The services that can drop an upload reference return the released URLs together with their current result. The response models do not carry them, so nothing new appears in the JSON. For example, `save_form` returns its `DeckSavedResponse` together with the released list.
  - `collection.update_binder`, `set_binder_image`: the old `image_url`, when it changes.
  - `collection.delete_binder`, `delete_binders`: the `image_url` of every deleted binder.
  - `decks.save_form`, `set_uploaded_cover`: the old cover, when it changes.
  - `decks.delete`, `delete_all`: the `image_url` of every deleted deck (read before the delete).
- Each service flushes, then filters its candidates through `released_uploads` in the same transaction, so a URL that another row still uses is never in the list.
- `web/uploads.py` gets `discard(urls)`. It calls `storage.uploads.delete_image(root, url)` for each URL. It is called only after the `with db.unit_of_work()` block ends without an error. An `OSError` while deleting is logged as a warning and does not change the answer, because the database change is already committed. A file that is already gone is not an error (`delete_image` already handles this).
- Upload flow for binder and deck updates (two units of work): (1) the form change commits and its released URLs are discarded; (2) `store()` writes the new file; (3) the new URL commits, the old upload URL is released and then discarded. When (3) fails, the new file is an orphan. This is the current behaviour, and it is accepted.
- `storage/uploads.save_image` no longer deletes earlier files by prefix, and its docstring changes to match. Storage stays free of database access. `services/upload_move` still works: it never depended on the prefix wipe.
- Race between commit and unlink: after a URL is released, no row uses it, so `check_tile_url` refuses it for every user. No request can claim the file before it is deleted.

### Layers and limits

- Blueprint → service → repository. Files are deleted only through `storage/uploads.py`, called from `web/uploads.py`.
- No schema change and no migration. Rows that already point at another user's upload are not checked again. The cleanup protects them (see `image_in_use`).

### Docs

- `docs/dev/security.md`:
  - Uploads: the owner-only acceptance rule, the cleanup after commit, and that `save_image` no longer deletes files by prefix.
  - Ownership: a tile URL may point only at your own uploads.
  - CSP paragraph: `/uploads/` URLs also need the owner check.
- AGENTS.md "Tile images": one sentence on the owner check and the cleanup.
- `docs/user/features.md` or `troubleshooting.md`, if they describe tile uploads: a deleted or replaced upload is removed.

## Testing Decisions

Write the tests first, in `tests/web/test_uploads.py` (or a new `tests/web/test_tile_uploads.py`), and see them fail before the fix. If one of the two problems does not show up in a test, report that and do not fix it. Assert only external behaviour: status codes, flashes, JSON, rows, and files in `UPLOAD_DIR`.

Problem 1:
- B saves A's upload URL on a binder (create and update) and on a deck (`/update_deck` header-only and full, `/api/deck/save_draft`). The answer is a field error on `image_url`, B's row is not changed, and `GET` of the URL as B answers 404.
- An `/uploads/` URL that does not exist gets exactly the same error text as A's URL.
- Editing your own binder or deck while sending its current upload URL again succeeds, and the image stays.
- Your own upload copied to another of your binders or decks is accepted and served.
- Scryfall URLs and an empty URL behave as before.

Problem 2:
- Deleting a binder (single and batch) or a deck (single and `/delete_all_decks`) with an upload removes the file.
- Replacing an upload with a Scryfall URL, a picked card or an empty URL removes the file. Replacing it with a new upload removes the old file and keeps the new one (`test_a_new_upload_replaces_the_old_file` keeps passing).
- A file shared by two of your own rows stays until the last row stops using it.
- A database change that fails removes no file. For example, make the commit fail with a patched repository call, or delete a binder that is gone or belongs to someone else.
- A row of another user that already points at the file (inserted directly, like data from before this fix) keeps the file when the owner deletes their row.

`test_ownership.py` and `test_accounts.py` keep passing. Done when `uv run pytest --cov`, `uv run ruff check .`, `uv run mypy` and the strict mypy run from AGENTS.md pass.

## Out of Scope

- Removing orphan files that are already on disk.
- Checking or fixing existing rows that point at another user's upload.
- Any database schema change.
- Non-upload local paths (for example old `/static/...` URLs): the schema still accepts them as before.
- Commit or push without the owner's permission.

## Further Notes

- The two problems come from reading the code (see `problem.md`). The tests are the proof.
- Work only on the branch above. Do not touch uncommitted work of others (for example `.scratch/interactive-deckbuilder/`).
- When done, report what changed and what was not checked (for example the browser behaviour of the edit forms).
