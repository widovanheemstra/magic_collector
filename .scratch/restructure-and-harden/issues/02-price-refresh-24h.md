# 02: Refresh prices at most once per 24 hours per card

**What to build:** Scryfall updates prices once a day and asks clients to cache for at least 24 h. Store when a card's prices were last refreshed and make every price refresh skip cards refreshed less than 24 h ago. A user cannot force an earlier refresh (decision D18); the UI explains when the next refresh is possible.

**Blocked by:** 01

**Status:** ready-for-agent

**Requirements:** C5; terms T5

## Acceptance criteria

- [ ] New column `cards.prices_updated_at` (UTC ISO timestamp) added in `init_db()` with the existing additive `ALTER TABLE` pattern; `store_cards`, `store_single_card` and the bulk loader set it
- [ ] `/update_collection_prices` only requests cards whose `prices_updated_at` is null or older than 24 h; the JSON response reports how many were skipped as fresh
- [ ] When everything is fresh, no HTTP call is made and the UI shows "Prices are up to date. Next refresh possible after <time>."
- [ ] `/refresh_card/<id>` (single card) follows the same 24 h rule for prices (other card data may still be refreshed)
- [ ] Tests: second refresh within 24 h makes no Scryfall call (mocked transport); a card older than 24 h is refreshed; skipped count is reported
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

