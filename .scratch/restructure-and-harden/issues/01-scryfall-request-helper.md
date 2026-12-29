# 01: Shared Scryfall request helper: headers, rate limits, 429 back-off

**What to build:** Today the app and `load_bulk_cards.py` call `api.scryfall.com` directly with `requests`, with wrong pauses (0.1 s on `/cards/collection`, none on `/cards/search` paging), no 429 handling, and the bulk loader sends no `User-Agent`/`Accept`. Add one small module (`scryfall_client.py` at the repo root for now; ticket 14 moves it into the package) with a single `request(method, path, **kwargs)` entry point that every Scryfall call in `app.py` and `load_bulk_cards.py` uses. It sets the required headers, enforces per-endpoint minimum intervals with one process-wide limiter, and handles HTTP 429 with a back-off.

**Blocked by:** None

**Status:** done

**Requirements:** C2, C3, C4 (prepares C1); terms T1–T4

## Acceptance criteria

- [x] Every request sends `User-Agent: MagicCollector/<version>` (version from package metadata, fallback `0.0.0`) and `Accept: application/json`; the `SCRYFALL_USER_AGENT` override is removed (one accurate value only)
- [x] Minimum interval ≥ 500 ms between calls to `/cards/search`, `/cards/named`, `/cards/random`, `/cards/collection`; ≥ 6 s for `/cards/manifest`; ≥ 100 ms for every other path; limits are tracked per endpoint group in one shared limiter (thread-safe)
- [x] On HTTP 429: wait max(30 s, `Retry-After`) and retry, at most 2 retries; after that raise a clear `ScryfallRateLimited` error that routes turn into a user-visible message (not a 500, no stack trace)
- [x] Timeouts stay at 30 s; network errors raise a `ScryfallError` subclass
- [x] All existing Scryfall call sites use the helper: `get_scryfall_sets`, `get_cards_by_set` (incl. `next_page`), `get_card_from_scryfall`, `update_collection_prices`, `sync_missing_cards_from_scryfall`, and `load_bulk_cards.py` (`/sets`, `/bulk-data`). The bulk file download from `*.scryfall.io` also sends the headers (no rate limit needed there)
- [x] The ad-hoc `time.sleep(0.1)` calls are removed
- [x] Unit tests with a fake clock and a mocked transport cover: headers present, interval per endpoint group, 429 → wait → retry, repeated 429 → error
- [x] A test fails if any tracked `*.py` file other than the helper contains `api.scryfall.com` (simple source scan; `tests/` and the standalone smoke script `test_api.py` are excluded)
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Notes

Keep the helper free of Flask so the bulk loader can use it. The sleep function and clock are injectable for tests.

## Comments


- Done in 940a07e (helper), 39462e0 and 3470378 (429 handling and docs). Verified 2026-12-29: full suite passes.
