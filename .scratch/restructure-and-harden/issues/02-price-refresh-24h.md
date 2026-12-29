# 02: Refresh prices at most once per 24 hours per card

**What to build:** Scryfall updates prices once a day and asks clients to cache for at least 24 h. Store when a card's prices were last refreshed and make every price refresh skip cards refreshed less than 24 h ago. A user cannot force an earlier refresh (decision D18); the UI explains when the next refresh is possible.

**Blocked by:** 01

**Status:** done

**Requirements:** C5; terms T5

## Acceptance criteria

- [x] New column `cards.prices_updated_at` (UTC ISO timestamp) added in `init_db()` with the existing additive `ALTER TABLE` pattern; `store_cards`, `store_single_card` and the bulk loader set it
- [x] `/update_collection_prices` only requests cards whose `prices_updated_at` is null or older than 24 h; the JSON response reports how many were skipped as fresh
- [x] When everything is fresh, no HTTP call is made and the UI shows "Prices are up to date. Next refresh possible after <time>."
- [x] `/refresh_card/<id>` (single card) follows the same 24 h rule for prices (other card data may still be refreshed)
- [x] Tests: second refresh within 24 h makes no Scryfall call (mocked transport); a card older than 24 h is refreshed; skipped count is reported
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments


- Implemented in 4ba35be, c535248 and 968e3f7 (`price_freshness.py`, `card_store.upsert_card`, `/update_collection_prices`, `/refresh_card/<id>`); tests in `tests/web/test_price_refresh.py` (12). Verified 2026-12-29: full suite 183 passed. The rule is documented in AGENTS.md (Price refresh rule) and GLOSSARY.md; no user-facing docs page exists yet (ticket 30).
