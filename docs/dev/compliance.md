# Compliance rules

Magic Collector uses Scryfall data and Wizards of the Coast content. The Scryfall API rules and the Wizards Fan Content Policy are binding (spec decision D14, requirements C1–C14). Source terms: [scryfall-and-wizards-terms.md](../compliance/scryfall-and-wizards-terms.md). Reasons: [ADR 0008](../adr/0008-scryfall-and-fan-content-compliance.md).

"Now" means the rule applies when the app runs locally. "Online" means it applies once the site is public.

## Do and don't

| # | When | Do | Don't |
| --- | --- | --- | --- |
| C1 | now | Call Scryfall only through `integrations.scryfall.request()`. | Add a direct `requests` call to `api.scryfall.com`. A test scans for it. |
| C2 | now | Send `User-Agent: MagicCollector/<version>` and an `Accept` header (the helper does it). | Fake a browser User-Agent or leave the headers out. |
| C3 | now | Keep the helper's spacing: 500 ms for search/named/random/collection, 6 s for manifest, 100 ms otherwise. | Call Scryfall in parallel or in a tight loop. |
| C4 | now | On HTTP 429 wait at least 30 s, retry a limited number of times, then show a clear error. | Retry at once or forever. |
| C5 | now | Store results and reuse them for at least 24 h. Refresh a card's prices at most once per 24 h (`price_freshness.py`). | Add a way to force an earlier price refresh. |
| C6 | now | Use bulk data (`scripts/load_bulk_cards.py`) for large lookups. | Fetch many cards one by one from the API. |
| C7 | now | Keep the exact Fan Content disclaimer and the Scryfall/price notice in every page footer and in the README. | Edit the disclaimer text or drop it from a page. A test checks every page. |
| C8 | now | Show full card images whole (`object-fit: contain`, or the Scryfall `small`/`normal` size). | Crop, stretch, filter, colour-shift or watermark a full card image. |
| C9 | now | Show "Illustrated by <artist> · © Wizards of the Coast" with every art crop. | Show an art crop with no credit. |
| C10 | now | Fetch card images from Scryfall at run time. | Commit Wizards card images or Scryfall data to the repo. A test checks `static/`. |
| C11 | online | Keep card, set and search pages free and public. Ask for an account only for personal data. | Put the card data behind a login or a paywall. |
| C12 | now | Use the plain-text name "Magic Collector". | Use Wizards or Scryfall logos or symbols as app branding, or imply endorsement. |
| C13 | online | Rate-limit public JSON endpoints. | Offer an open card-data API or a proxy for Scryfall. |
| C14 | online | Keep ads or donations only where they do not block access. | Sell or license the content, or gate it behind payment. |

## Card images

### Rules

1. Never crop, stretch, filter, colour-shift or put a logo or watermark on a full card image. Scale the whole card: `object-fit: contain`, or use the Scryfall `small`/`normal` size. A test scans the known full-card selectors for `object-fit: cover`.
2. An art crop (`art_crop`) may fill a cover area, but the same view must show "Illustrated by <artist> · © Wizards of the Coast".
3. A deck or binder tile that shows a card image stores `image_card_id` (the card's Scryfall id). The id is the UUID in the image URL (`domain/card_images.card_id_from_image_url`), and every write of a tile image sets or clears it.
4. If a tile image is a full card (a Scryfall URL that is not `/art_crop/`), the tile scales it (`mc-cover-contain`, `mc-head-cover-card`).
5. Images the user uploads or links to keep their own look and show no credit.

### Where card images appear

| Place | Image | Rule |
| --- | --- | --- |
| Card tile, card detail (`.mc-img-card`) | full card | contain |
| Deck overview, hover popup, home "recent" (`.mc-db-preview-img`, `.mc-hover-pop img`, `.mc-recent-card img`) | full card | contain |
| Deck-builder search (`.mc-adv-card-img`, `.mc-db-result-img`) | full card | contain |
| Decks list cover, deck view header, binder header, binder tiles | art crop (or user image) | credit shown when `image_card_id` is set |
