# 23: Safe image uploads in a configurable upload folder

**What to build:** Uploads are stored in `static/` and accept SVG (stored XSS). Move them to `UPLOAD_DIR` outside the code tree and validate them properly.

**Blocked by:** 11

**Status:** done

**Requirements:** S3, S14

## Acceptance criteria

- [x] `storage/uploads.py` is the only upload path; allowed: JPEG, PNG, WebP, GIF; SVG rejected
- [x] Content verified with Pillow (decode + format check), not only by extension; images re-encoded to strip metadata; max size via `MAX_CONTENT_LENGTH` (setting, default 5 MB) and max pixel dimensions
- [x] Files saved under `Settings.upload_dir` (default `./instance/uploads`), served by a dedicated route with `X-Content-Type-Options: nosniff` and a safe `Content-Type`
- [x] Existing uploads in `static/group_images` and `static/deck_images` are moved by a CLI/migration step and their URLs updated
- [x] Tests: SVG rejected, fake extension rejected, oversize rejected (413), valid image stored and served
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

- 2026-12-29 (Claude Opus 5.5): done. `storage/uploads.py` checks with Pillow (verify + reopen, format JPEG/PNG/WebP/GIF, each side at most 4096 px, at most 200 frames), re-encodes (drops metadata; animations kept) and stores under `Settings.upload_path` (`UPLOAD_DIR`, default `instance/uploads`) with generated names. `/uploads/<kind>/<name>` serves them with a fixed Content-Type, `nosniff` and a sandbox CSP. `MAX_UPLOAD_MB` (default 5) sets `MAX_CONTENT_LENGTH` (413). The image is checked before the first write and stored only after the commit, so a refused image or a failed save leaves nothing behind (this also closes review item 1's orphan-file note). `magic-collector move-uploads` moves old `static/group_images` and `static/deck_images` uploads; SVGs and missing files are cleared and reported, old files are left in place. Tests: `tests/web/test_uploads.py`.
- Follow-up, not done: deleting a binder or deck, or switching its tile to a URL or a picked card, leaves the old uploaded file in `UPLOAD_DIR` (`storage.uploads.delete_image` exists for it).
