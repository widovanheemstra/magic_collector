# 14: Scryfall integration module, Pydantic payloads and bulk loader CLI

**What to build:** Move the helper from ticket 01 into `magic_collector/integrations/scryfall.py`, validate Scryfall payloads with Pydantic, and turn `load_bulk_cards.py` into a CLI command that uses the same storage code as the app (the duplicated `store_cards`, `store_sets`, `save_*_history` copies are deleted).

**Blocked by:** 01, 11, 13

**Status:** done

**Requirements:** C1, C6; terms T4

## Acceptance criteria

- [x] `integrations/scryfall.py` exposes typed functions (`get_sets`, `get_set_cards`, `get_card`, `get_cards_collection`, `get_bulk_data_info`, `download_bulk_file`) built on the rate-limited client
- [x] `schemas/scryfall.py`: Pydantic models for set, card (incl. `card_faces`, `image_uris`, `prices`, `legalities`) and bulk-data info, `extra="allow"`; invalid payloads raise a clear error
- [x] `services/catalog_sync.py` stores sets/cards (one implementation) and is used by `/fetch_sets`, `/fetch_cards/<set>`, `/refresh_card/<id>` and the CLI
- [x] `magic-collector load-bulk` replaces `load_bulk_cards.py` (file deleted); `backfill_a_prefix_cards.py` becomes `magic-collector backfill-a-prefix`
- [x] Bulk loading uses the bulk data file, never per-card API calls (C6)
- [x] Source-scan test from ticket 01 now allows the Scryfall host only in `integrations/scryfall.py`
- [x] Tests for ingest move from mocking module functions to mocking the HTTP transport; `docs/dev/` gets a short Scryfall section (limits, bulk vs. API thresholds)
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

- Already done (ticket 11 pass): the helper lives at `integrations/scryfall.py`; `services/catalog_sync.upsert_card` is the single card writer and `repositories/history.py` the history writers. Remaining: Pydantic payloads, typed functions, the CLI commands, and deleting `scripts/load_bulk_cards.py` and `scripts/backfill_a_prefix_cards.py`.
- Done. Typed functions and `ScryfallPayloadError` in `integrations/scryfall.py`; models in `schemas/scryfall.py`; `catalog_sync` holds `sync_sets`, `sync_set_cards`, `refresh_card`, `sync_missing_cards`, `load_bulk`; `services/a_prefix_backfill.py` holds the backfill. The scripts are gone; `magic-collector load-bulk [-y]` and `backfill-a-prefix` replace them. Tests use the `scryfall` transport fixture. `pydantic` is now a direct dependency (`uv.lock` edited by hand, `uv lock --check` passes). The source scan still exempts `scripts/smoke_scryfall_api.py` (standalone smoke test). `update_collection_prices` still calls `request()` directly (it needs the raw HTTP errors for its per-batch messages); it moves with the collection surface (ticket 18).
