# 03: Select and delete binders in batch

**What to build:** A "Select" button in the Binders section header turns on select mode: clicking a tile selects it instead of opening it, and an action bar offers "Delete N binders". A confirmation modal says the cards stay in My Collection. One POST deletes all selected binders in one `unit_of_work()`; My Collection, missing ids and other users' ids are skipped silently. Select mode also covers binders hidden beyond the first 10 ("View all").

**Blocked by:** 02

**Status:** done

- [x] Select mode toggles on/off; tiles show a selected state
- [x] Confirmation modal with the count
- [x] New POST route deletes the listed binders; CSRF and login guard apply
- [x] My Collection, missing and foreign ids are skipped (ownership test)
- [x] Pool quantities are unchanged after delete
- [x] Page JS in `static/js/pages/collection.js`, no inline JS

## Comments

### 2026-12-30 — completed

- `POST /collection_groups/delete` with JSON `{"group_ids": [...]}` (`DeleteBindersRequest`: ints only, 1–1000, repeats dropped) answers `DeletedResponse` `{success, message, deleted}`. `services/collection.delete_binders` deletes in one `unit_of_work()` and skips My Collection, missing and foreign ids (`repositories/collection.is_custom_binder`).
- `/collection`: a **Select** button in the Binders tools row; in select mode a tile click selects instead of opening (capture listener in `pages/collection.js`), unselected tiles grey out, and every binder shows (`.is-selecting` lifts the overview limit). The bar's "Delete N binders" opens `#deleteBindersModal`; Delete posts and reloads.
- Tests: `tests/web/test_binder_batch_delete.py` (7) and a new row in the `test_ownership.py` attack list.
- Browser check by the owner still to do.

### 2026-12-30 — owner feedback: greying and checkmark missing, bar box

- Root cause of the missing grey / checkmark: not the CSS rules, but a stale `app.css`. The service worker answers `/static/` cache-first, and SPA navigation keeps the stylesheet of the first full load, so the browser ran the new JS with the old CSS. Fix: `web/static_versions.py` adds `?v=<mtime>` to every `url_for('static', ...)`; `sw.js` drops older versions of a file and falls back to any cached version offline. Tests in `test_static_assets.py`; `conftest.script_tag` / `_LOCAL_SCRIPT` accept the version.
- The selection bar box is gone: select mode shows only a "Delete N binders" button (hidden outside select mode, disabled at 0).
