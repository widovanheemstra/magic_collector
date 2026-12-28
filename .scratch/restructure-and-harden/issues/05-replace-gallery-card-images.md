# 05: Remove committed card images and replace the tile gallery

**What to build:** `static/group_gallery/` contains 45 full Wizards card images committed to the public repo. Remove them and replace the "project gallery" tile picker with picking a card: the user searches for a card with the existing card search and its Scryfall image becomes the tile (decision D16). User uploads keep working.

**Blocked by:** 04

**Status:** ready-for-agent

**Requirements:** C10; terms T9

## Acceptance criteria

- [ ] All 45 images in `static/group_gallery/` are deleted from the working tree; the folder and `GALLERY_DIR` are removed; `.gitignore` blocks re-adding images there
- [ ] `/api/tile_gallery_images` and the gallery grid in `base.html` are replaced by a "Pick a card" picker that reuses an existing card search endpoint (e.g. `/api/deck_add_search` style) and shows card thumbnails
- [ ] Picking a card stores the card's Scryfall `art_crop` URL as the tile and sets `image_card_id` (ticket 04), so the artist credit appears
- [ ] Existing binders/decks whose `image_url` points to a removed gallery file fall back to the default tile (no broken images); a one-time clean-up in `init_db()` sets those URLs to null
- [ ] Uploading your own image still works unchanged
- [ ] A test fails if any `.jpg/.jpeg/.png/.webp` file under `static/` other than the app icons is tracked by git (scan `git ls-files` when available, else the filesystem, excluding the `.gitkeep` upload folders)
- [ ] Web tests cover: picker endpoint returns card results, choosing a card sets `image_url` + `image_card_id`, a missing gallery URL falls back
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Out of scope

Removing the images from the git history (ticket 31).

## Comments

