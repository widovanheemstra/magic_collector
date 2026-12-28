# 04: Show card images unaltered and credit the artist for art crops

**What to build:** Some CSS crops full card images (`.mc-head-cover` is 44 × 44 `object-fit: cover`), which cuts off the artist and copyright line, and deck tiles use Scryfall `art_crop` images without an artist credit. Make every place that shows a card image comply. For tiles that come from a card, remember which card it is so the credit can be shown.

**Blocked by:** None

**Status:** ready-for-agent

**Requirements:** C8, C9; terms T10

## Acceptance criteria

- [ ] Audit all CSS and templates that show Scryfall card images (full card or art crop); list them in the ticket comments
- [ ] Full card images are never cropped, stretched, filtered, colour-shifted or overlaid with logos/watermarks; thumbnails scale the whole card (`object-fit: contain`) or use the Scryfall `small`/`normal` sizes
- [ ] New nullable column `image_card_id` on `decks` and `collection_groups` (additive `ALTER TABLE` in `init_db()`); set whenever a tile image comes from a card (e.g. `selection_add_to_deck` art crop)
- [ ] Backfill: for existing tiles whose URL is a Scryfall image URL, derive the card id from the URL (the UUID in the path) and store it
- [ ] Where a tile shows an art crop (decks list, deck view header, binder header), the same view shows "Illustrated by <artist> · © Wizards of the Coast"
- [ ] The binder/deck header cover (`.mc-head-cover`, decision D17) shows the card's art crop with that credit when the tile is a card; user-uploaded images keep the current look
- [ ] Web tests: a deck and a binder with a card tile render the artist credit; a test fails if `object-fit: cover` is used on a selector applied to full card images (CSS scan of the known selectors)
- [ ] `docs/dev/compliance.md` (or a section in the README until ticket 10 exists) lists the image rules
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

