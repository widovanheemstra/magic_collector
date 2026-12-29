# 11: Search filter fixes — set code case and numeric price range

**What to build:** Searching with the `set` filter returns the cards of that set (the parameter is matched against the lowercase codes the app stores), and the SQLite `price_min` / `price_max` filters compare the stored JSON string prices numerically instead of lexicographically.

**Blocked by:** None (found during ticket 02 review)

**Status:** done

- [x] `/search?set=tst` returns cards from that set and not from other sets
- [x] `price_min` and `price_max` filter string-priced cards numerically on SQLite
- [x] Pagination links preserve `set` together with the other filters

## Comments

### 2026-12-28 — completed

- Commit: `9e64fb6`.
- Root cause:
  - `search_cards()` uppercased the `set` parameter while sets and cards store lowercase codes, so the SQLite `c.set_code = ?` condition never matched (and the Elasticsearch term query would miss too).
  - `json_extract(c.prices, ...)` returns the stored JSON strings; in SQLite text sorts above every number, so `price_min` was effectively always true and `price_max` effectively always false.
- Fix: `set_code` normalized to lowercase; both price bounds wrapped in `CAST(... AS REAL)`.
- Tests added in `tests/test_search.py`: set filter, price range on string-priced cards, and `set` included in the pagination filter-preservation assertion (fixtures now use the string prices production uses).
- `uv run pytest` → **20 passed**.
- Supports ticket 07 ("Existing rarity, mana-value, and price-range filters keep working").
