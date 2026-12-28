# 23: Safe image uploads in a configurable upload folder

**What to build:** Uploads are stored in `static/` and accept SVG (stored XSS). Move them to `UPLOAD_DIR` outside the code tree and validate them properly.

**Blocked by:** 11

**Status:** ready-for-agent

**Requirements:** S3, S14

## Acceptance criteria

- [ ] `storage/uploads.py` is the only upload path; allowed: JPEG, PNG, WebP, GIF; SVG rejected
- [ ] Content verified with Pillow (decode + format check), not only by extension; images re-encoded to strip metadata; max size via `MAX_CONTENT_LENGTH` (setting, default 5 MB) and max pixel dimensions
- [ ] Files saved under `Settings.upload_dir` (default `./instance/uploads`), served by a dedicated route with `X-Content-Type-Options: nosniff` and a safe `Content-Type`
- [ ] Existing uploads in `static/group_images` and `static/deck_images` are moved by a CLI/migration step and their URLs updated
- [ ] Tests: SVG rejected, fake extension rejected, oversize rejected (413), valid image stored and served
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

