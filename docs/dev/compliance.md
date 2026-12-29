# Compliance rules for card images

These rules come from the Scryfall and Wizards of the Coast terms (requirements C8 and C9 in `.scratch/restructure-and-harden/spec.md`).

## Rules

1. Never crop, stretch, filter, colour-shift or put a logo or watermark on a full card image. Scale the whole card: `object-fit: contain`, or use the Scryfall `small`/`normal` size. A test scans the known full-card selectors for `object-fit: cover`.
2. An art crop (`art_crop`) may fill a cover area, but the same view must show "Illustrated by <artist> · © Wizards of the Coast".
3. A deck or binder tile that shows a card image stores `image_card_id` (the card's Scryfall id). The id is the UUID in the image URL (`domain/card_images.card_id_from_image_url`), and every write of a tile image sets or clears it.
4. If a tile image is a full card (a Scryfall URL that is not `/art_crop/`), the tile scales it (`mc-cover-contain`, `mc-head-cover-card`).
5. Images the user uploads or links to keep their own look and show no credit.

## Where card images appear

| Place | Image | Rule |
| --- | --- | --- |
| Card tile, card detail (`.mc-img-card`) | full card | contain |
| Deck overview, hover popup, home "recent" (`.mc-db-preview-img`, `.mc-hover-pop img`, `.mc-recent-card img`) | full card | contain |
| Deck-builder search (`.mc-adv-card-img`, `.mc-db-result-img`) | full card | contain |
| Decks list cover, deck view header, binder header, binder tiles | art crop (or user image) | credit shown when `image_card_id` is set |
