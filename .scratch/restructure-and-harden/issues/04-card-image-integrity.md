# 04: Show card images unaltered and credit the artist for art crops

**What to build:** Some CSS crops full card images (`.mc-head-cover` is 44 × 44 `object-fit: cover`), which cuts off the artist and copyright line, and deck tiles use Scryfall `art_crop` images without an artist credit. Make every place that shows a card image comply. For tiles that come from a card, remember which card it is so the credit can be shown.

**Blocked by:** None

**Status:** done

**Requirements:** C8, C9; terms T10

## Acceptance criteria

- [x] Audit all CSS and templates that show Scryfall card images (full card or art crop); list them in the ticket comments
- [x] Full card images are never cropped, stretched, filtered, colour-shifted or overlaid with logos/watermarks; thumbnails scale the whole card (`object-fit: contain`) or use the Scryfall `small`/`normal` sizes
- [x] New nullable column `image_card_id` on `decks` and `collection_groups` (additive `ALTER TABLE` in `init_db()`); set whenever a tile image comes from a card (e.g. `selection_add_to_deck` art crop)
- [x] Backfill: for existing tiles whose URL is a Scryfall image URL, derive the card id from the URL (the UUID in the path) and store it
- [x] Where a tile shows an art crop (decks list, deck view header, binder header), the same view shows "Illustrated by <artist> · © Wizards of the Coast"
- [x] The binder/deck header cover (`.mc-head-cover`, decision D17) shows the card's art crop with that credit when the tile is a card; user-uploaded images keep the current look
- [x] Web tests: a deck and a binder with a card tile render the artist credit; a test fails if `object-fit: cover` is used on a selector applied to full card images (CSS scan of the known selectors)
- [x] `docs/dev/compliance.md` (or a section in the README until ticket 10 exists) lists the image rules
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments


- Audit (every place a Scryfall card image is shown):
  - Full cards: `.mc-img-card` (card tile, card detail), `.mc-db-preview-img` (deck overview), `.mc-hover-pop img` (hover popup), `.mc-recent-card img` (home), `.mc-adv-card-img` and `.mc-db-result-img` (deck-builder search results), `.mc-img-thumb*` (already contain/auto). All were `object-fit: cover`; now `contain`. Deck-builder search results now return the `normal`/`small` image, not the art crop.
  - Art crops: deck tiles (`.mc-deck-cover`, decks list), deck view header cover, binder header cover (`.mc-head-cover`), binder tiles (`.mc-binder-cover`). These now credit the artist. A tile whose URL is a Scryfall full-card image (not `/art_crop/`) is scaled with `contain` (`.mc-cover-contain`, `.mc-head-cover-card`). "Deck from binder" now uses the art crop instead of the full card.
  - Uploaded or external images keep the old look and show no credit.
- `init_db()` no longer exists (ticket 12), so the column is Alembic revision `0002_tile_image_card_id` (`decks.image_card_id` was already in the baseline). It also backfills both tables from the UUID in Scryfall image URLs. `domain/card_images.py` holds the URL rule; every write of a tile image derives `image_card_id` from the URL, so a URL that is not a card clears it.
- Tests: `tests/web/test_card_images.py`, plus a backfill test in `tests/test_migrations.py`. Visual check of the new header cover in a browser still to do.
