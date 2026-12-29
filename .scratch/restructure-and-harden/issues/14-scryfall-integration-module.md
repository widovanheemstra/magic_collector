# 14: Scryfall integration module, Pydantic payloads and bulk loader CLI

**What to build:** Move the helper from ticket 01 into `magic_collector/integrations/scryfall.py`, validate Scryfall payloads with Pydantic, and turn `load_bulk_cards.py` into a CLI command that uses the same storage code as the app (the duplicated `store_cards`, `store_sets`, `save_*_history` copies are deleted).

**Blocked by:** 01, 11, 13

**Status:** ready-for-agent

**Requirements:** C1, C6; terms T4

## Acceptance criteria

- [ ] `integrations/scryfall.py` exposes typed functions (`get_sets`, `get_set_cards`, `get_card`, `get_cards_collection`, `get_bulk_data_info`, `download_bulk_file`) built on the rate-limited client
- [ ] `schemas/scryfall.py`: Pydantic models for set, card (incl. `card_faces`, `image_uris`, `prices`, `legalities`) and bulk-data info, `extra="allow"`; invalid payloads raise a clear error
- [ ] `services/catalog_sync.py` stores sets/cards (one implementation) and is used by `/fetch_sets`, `/fetch_cards/<set>`, `/refresh_card/<id>` and the CLI
- [ ] `magic-collector load-bulk` replaces `load_bulk_cards.py` (file deleted); `backfill_a_prefix_cards.py` becomes `magic-collector backfill-a-prefix`
- [ ] Bulk loading uses the bulk data file, never per-card API calls (C6)
- [ ] Source-scan test from ticket 01 now allows the Scryfall host only in `integrations/scryfall.py`
- [ ] Tests for ingest move from mocking module functions to mocking the HTTP transport; `docs/dev/` gets a short Scryfall section (limits, bulk vs. API thresholds)
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments


- Ticket 02 added `card_store.py` at the repo root: `upsert_card` plus the `save_legalities_history` / `save_card_keywords` / `save_prices_history` helpers, shared by `app.py` and `load_bulk_cards.py`. This is the seed of `services/catalog_sync.py` (upsert) and `repositories/history.py` (history writes); move it there and delete the root file.
