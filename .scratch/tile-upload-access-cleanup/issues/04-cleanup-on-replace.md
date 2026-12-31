# 04: Remove the old upload file when a tile image is replaced

**What to build:** Replacing an uploaded tile image (with another upload, a URL, a picked card or no image) removes the old file once no row uses it, using `released_uploads` and `web/uploads.discard` from ticket 03. `storage/uploads.save_image` stops deleting earlier files by `binder-<id>-` / `deck-<id>-` prefix; the service handles the old file as a released URL instead.

- `collection.update_binder`, `set_binder_image`, `decks.save_form`, `set_uploaded_cover` return the old `image_url` as a released candidate when it changes (filtered through `released_uploads` after a flush), together with their current result.
- Upload flow for binder and deck updates (two units of work): (1) the form change commits and its released URLs are discarded; (2) `store()` writes the new file; (3) the new URL commits, the old upload URL is released and discarded. When (3) fails, the new file is an orphan: accepted, current behaviour.
- `save_image` docstring updated; storage stays free of database access; `services/upload_move` keeps working.

Write the tests first and see them fail.

Spec: `../spec.md` (Cleanup, problem 2).

**Blocked by:** 03

**Status:** done

- [x] Replacing a binder upload with a Scryfall URL, a picked card or an empty URL removes the file
- [x] Same for a deck cover (`/update_deck`, `/api/deck/save_draft` where it changes the cover)
- [x] Replacing an upload with a new upload removes the old file and keeps the new one (`test_a_new_upload_replaces_the_old_file` keeps passing)
- [x] A file shared with another of your rows stays when one row replaces its image
- [x] A new upload on binder N never removes a file that another row shares, even when N reuses the id of a deleted binder that had the same prefix (found in the review of 01/03)
- [x] A failing database change removes no file
- [x] `save_image` no longer deletes by prefix; `move-uploads` tests keep passing
- [x] `docs/dev/security.md` Uploads: `save_image` no longer deletes by prefix; `docs/user/features.md` / `troubleshooting.md` (if they describe tile uploads): a deleted or replaced upload is removed
- [x] pytest --cov, ruff, mypy (baseline and strict) pass; report what was not checked (browser behaviour of the edit forms)

## Comments

### 2026-12-30 — completed

- Red first: replacing a binder or deck upload with a Scryfall URL or with nothing left the file behind, and a new upload on binder N deleted a file that another binder still shared (the name-prefix delete in `save_image`).
- `collection.update_binder` and `set_uploaded_binder_image` now return the released URLs, and so do `decks.save_form` (a `(response, released)` pair) and `set_uploaded_cover`. A private `_write_binder_image` / `_set_cover` reads the old URL, writes the new one, and passes the old one through `released_uploads` when it changed. The blueprints `discard` after each unit of work. The checked `collection.set_binder_image` had no callers since ticket 01 and is gone.
- `storage/uploads.save_image` no longer deletes files by prefix. `test_a_new_upload_replaces_the_old_file` and the `move-uploads` tests still pass.
- `/api/deck/save_draft` always creates a new deck, so it never replaces a cover and releases nothing.
- A picked card arrives as a Scryfall URL in the same form field, so the Scryfall-URL tests cover it.
- Full suite: 717 passed, 93.2 % coverage. Ruff and mypy (baseline and strict) are clean. `uv lock --check` was not run in the sandbox; no dependencies changed.
- Not checked: the edit forms in a browser.
