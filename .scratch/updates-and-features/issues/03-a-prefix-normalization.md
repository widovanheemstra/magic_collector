# 03: "A-" card name normalization & backfill

**What to build:** Cards whose Scryfall names carry an "A-" prefix (e.g. Kaldheim and M20 Arena printings) are stored under normalized names, their existing rows are corrected in place, and their values stop reading zero. Every path that adds a card verifies and normalizes the name, so the problem cannot return. Quick-find, deck values, and deck validation resolve these cards by name.

**Blocked by:** 01 (Test harness)

**Status:** done

- [x] Name normalization strips the "A-" prefix from the stored name at every ingest path (single-card store, set bulk store, and both bulk loader scripts), including each face of double-faced cards
- [x] A one-time backfill re-fetches the affected existing rows by Scryfall id and stores corrected names and data
- [x] A card whose own prices are null falls back to its normalized twin's price in collection value, deck value, and display
- [x] The add-card process verifies/normalizes names as cards are stored, with a test per ingest path
- [x] Name-based lookups (quick-find, deck value, deck validation, autocomplete) find a formerly "A-" card by its normalized name
- [x] The backfill is safe to run twice (idempotent)

## Comments

### 2026-12-28 — completed

- Commits: `bef7ed6` (implementation + tests + docs), `dd1014e` (review fixes: lookup normalization before backfill, ES display fallback, in-place/DFC/dedupe backfill, seam + pricing docs, glossary).
- `uv run pytest` → **40 passed**; real `magic_collector.db` untouched (read-only inspection showed 20 stored "A-" cards, all priced-null and owned, each with a priced paper twin).
- Shared helper `card_names.py` (`normalize_card_name`, `normalize_card_faces`) imported by `app.py`, `load_bulk_cards.py` and `load_bulk_cards_to_elk.py`; applied in `store_single_card`, `store_cards`, `load_bulk_cards.store_cards` and `load_bulk_cards_to_elk.prepare_card_document`.
- Entered names normalized in deck add (`/deck/<id>/cards`), pasted decklist (`parse_decklist_text`/`/update_deck`), `/add_deck`, bulk-add resolver, quick-find (`/api/card_by_name`), autocomplete (`/api/card_names`) and deck validation; legacy "A-" deck names are resolved by normalized name (values, rows, colors, add-to-collection) even before backfill runs.
- Price fallback: `resolve_card_price` (pure) + `price_with_fallback` (queries the normalized paper twin only when own price is null); wired into homepage/collection/binder/set values, tiles, search results (SQLite and ES display), card detail price strip and other cards, deck add search and deck values.
- Backfill: `uv run backfill_a_prefix_cards.py` (calls `app.backfill_a_prefix_cards()`): re-fetches affected cards by Scryfall id, normalizes names/faces, preserves `created_at`, merges duplicate legacy deck rows, reports failed ids for retry, no-op on second run.
- Review fixes included tests for unbackfilled fallback, legacy deck names, and DFC backfill with `created_at` preservation.
- To apply on the real database: back up `magic_collector.db`, run `uv run backfill_a_prefix_cards.py`, then re-run `uv run load_bulk_cards_to_elk.py` if the Elasticsearch index is in use.
- Known limitation (carry forward to ticket 07): the SQLite/ES search *price-range filters* still match only a card's own stored prices, so a null-priced "A-" card is excluded when a price range is set even though its displayed price uses the twin.
- Unblocks: none new (no ticket lists 03 as a blocker); 04, 07, 09 remain the open unblocked tickets.

### 2026-12-28 — backfill handles Scryfall removing the Arena cards

- Scryfall now returns 404 for the "A-" card IDs, names and set/collector numbers (confirmed live: `/cards/<id>`, `/cards/named?exact=A-…`, `/cards/m20/A-115` all 404; paper twins still resolve). The first real run fetched 0 and reported 20 failures.
- Commit `2d28fde`: `get_card_from_scryfall` returns None quietly on 404; `backfill_a_prefix_cards()` falls back to repairing the stored row in place (normalizes `name` and every face name, keeps oracle text, images and `created_at`), and reports `refetched` vs `repaired` counts.
- Verified against a copy of the real database: 20 cards repaired in place, 0 remaining "A-" names/faces, second run reports 0/0; the live database was not modified by verification.
- Rerun `uv run backfill_a_prefix_cards.py` to repair the live database.
