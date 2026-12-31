# 03: Remove the upload file when its binder or deck is deleted

**What to build:** Deleting a binder or deck removes its uploaded image from `UPLOAD_DIR`, unless another row (of any user) still uses it, and only after the database change has committed.

- New repository lookup `repositories/tile_images.image_in_use(session, url)`, across all owners on purpose (document it like the prefix lookups). It also protects rows that were shared between users before this fix.
- `services/tile_images.released_uploads(session, urls)`: after a flush, keeps the upload URLs from `urls` that no binder or deck uses.
- `collection.delete_binder`, `delete_binders`, `decks.delete`, `delete_all` read the `image_url` of each deleted row before the delete, flush, and return the released URLs together with their current result. Response models do not change; nothing new appears in the JSON.
- `web/uploads.py` gets `discard(urls)`: calls `storage.uploads.delete_image(root, url)` for each URL, only after the `with db.unit_of_work()` block ends without error. An `OSError` is logged as a warning and does not change the answer; a file that is already gone is not an error.

Write the tests first and see them fail. If the problem does not show in a test, report that and do not fix it.

Spec: `../spec.md` (Cleanup, problem 2).

**Blocked by:** None (adds to `services/tile_images.py` from 01 if it exists; create it otherwise)

**Status:** done

- [x] Deleting a binder (single and batch) with an upload removes the file
- [x] Deleting a deck (single and `/delete_all_decks`) with an upload removes the file
- [x] A file shared by two of your own rows stays until the last row is deleted
- [x] A row of another user pointing at the file (inserted directly) keeps the file when the owner deletes their row
- [x] A failing database change removes no file (patched repository call, or deleting a missing or foreign binder)
- [x] An `OSError` on unlink is logged and the answer is unchanged
- [x] `docs/dev/security.md` Uploads: cleanup after commit; AGENTS.md "Tile images": cleanup sentence
- [x] pytest --cov, ruff, mypy (baseline and strict) pass

## Comments

### 2026-12-30 — completed

- Red first: deleting a binder left its file in `UPLOAD_DIR` (`test_deleting_a_binder_removes_its_upload` failed before the fix). Problem 2 is confirmed for deletes.
- `repositories/tile_images.image_in_use` (all owners, documented) and `services/tile_images.released_uploads` (flushes, then keeps the upload URLs that no row uses). `repositories/decks.deck_image_urls` reads the covers before `delete_all`.
- New return values (response JSON unchanged): `collection.delete_binder` → `list[str]`; `delete_binders` → `(deleted, released)`; `decks.delete` → `list[str]`; `decks.delete_all` → `(count, released)`.
- `web/uploads.discard(urls)` runs after the `unit_of_work` block. An `OSError` is logged as a warning ("Could not delete released upload ...") and the answer does not change.
- Tests: single and batch binder deletes, single deck delete and `/delete_all_decks`, a file shared by three rows, a row of another user from before the fix, deleting someone else's binder, a failed commit (patched `delete_group` → 500, row and file kept), and an unlink error.
- Ticket 04 is still open: `save_image` still deletes earlier files by prefix, and replacing an image does not release the old file yet.
