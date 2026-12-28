# 07: Search overhaul — colors, owned-first filters, set picker, structured fields

**What to build:** Advanced search becomes the Scryfall-style tool requested: color pips with a clear selected state, always-enabled multi-select, a colorless symbol, and a mode toggle between exact **Colors** (AND semantics) and **Commander colors** (card's identity fits within the selection). "My collection only" sits at the front of its row, and when checked the set selection lists only sets present in the collection. The set selection is a type-to-filter, multi-select widget. New structured fields search card name, card text (symbol-aware), card type, and specific abilities — composed correctly on both search backends (Elasticsearch when available and not owned-only, SQLite otherwise). Existing rarity, mana-value, and price-range filters keep working.

**Blocked by:** 01 (Test harness)

**Status:** done

- [x] Color pips show a clear checked/selected state and multi-select works at any time
- [x] A colorless option exists and is accepted by server-side validation alongside WUBRG
- [x] Color mode toggle: exact colors (AND) vs Commander colors (identity ⊆ selection); both modes tested against known fixtures
- [x] "My collection only" is the first control in its row
- [x] With "My collection only" checked, the set list contains only sets present in the collection
- [x] Set selection supports typing to filter interactively and selecting multiple sets; multiple sets are honored in the query
- [x] Structured fields for card name, card text (including symbol-aware matching), card type, and abilities filter results correctly on the SQLite backend
- [x] The same structured fields work on the Elasticsearch backend when it is available
- [x] The owned-only rule (forces SQLite) still holds
- [x] Existing filters (rarity, mana value, price range) and pagination with preserved filter state still work
- [x] Tests cover each field and mode end to end through the test client

## Comments

### 2026-12-28 — completed

- Advanced search updates in `search_cards()` and `templates/search.html`:
  - Color pips are always-enabled multi-select checkboxes with a visible selected ring/tint (`:has(input:checked)` plus checked symbol); added the colorless `C` option and server validation for `WUBRG` + `C`.
  - Added the `color_mode` toggle: `exact` (AND: card identity contains every selected color; `C` requires empty identity) and `commander` (card identity is a subset of the selected colors).
  - Moved "My collection only" to the front of the filter row; when active the set list is restricted to sets with cards in the collection.
  - Replaced the single set dropdown with a multi-select checkbox list and type-to-filter input (`/static/js/search-filters.js`, pure helper tested with Node). Multiple `set` params (or comma-separated codes) are combined with OR.
  - Added structured fields `name`, `text`, `type`, `abilities` on SQLite (symbol-aware card text via `normalize_search_text`: case-insensitive symbols, hybrid component order, collapsed whitespace) and Elasticsearch (`match` / `match_phrase` clauses); `owned=1` still forces SQLite.
  - New filters and color mode are preserved in pagination links.
- Tests: `tests/test_search.py`, `tests/js/search_filters.test.mjs`, `tests/test_static_assets.py` cover color pips/colorless/modes, owned-first + owned set list, multi-set selection, all structured fields on SQLite and Elasticsearch, owned-only forcing SQLite, existing filters and pagination.
- `uv run pytest` → **97 passed**.
- Unblocks: 08 (selection mode on search results).

### 2026-12-28 — review fixes

- Made card-text search symbol-aware on Elasticsearch too: shared `search_text.normalize_search_text` feeds both SQLite matching and a new normalized `oracle_text_search` keyword field in the ES index/bulk loader; name/type/text/abilities now use wildcard substring queries on keyword fields, giving SQLite/ES parity (partial words and hybrid symbol order included).
- Added a `card_keywords` table and `keywords` ingestion (app set/single-card stores and the SQLite bulk loader), indexed into ES as `keywords`. Abilities search now matches keyword abilities (with an oracle-text fallback for legacy cards); a card whose rules text merely mentions "flying" no longer matches an `abilities=Flying` query.
- Removed the raw ES query-DSL assertions from tests; ES parity is asserted through rendered results on a client-boundary fake. Shared the Storm Captain fixture setup, removed undocumented `card_*` aliases, folded the `.mc-seg-opt` CSS rule, and removed unused set-picker data attributes.
- Fixed set-picker usability: Enter in the type-to-filter input no longer submits the search; checking "My collection only" unchecks non-owned sets before reloading the owned-only set list.
- For an existing Elasticsearch index, re-run `create_elk_index.py` (new fields) and `load_bulk_cards_to_elk.py`; SQLite refreshes cards to fill `card_keywords`.
- `uv run pytest` → **100 passed**.

### 2026-12-28 — UI refinements

- Moved "My collection only" above the set picker in a stacked `.mc-set-owned-group`.
- Set picker list is now a focus-triggered dropdown overlay under the textbox (shown with `:focus-within`, absolute-positioned over content below; all sets when empty, filtered while typing).
- Replaced the color-mode segmented control with an Exact/Any switch toggle placed under the six color pips (Any maps to the Commander-identity subset mode; `color_mode=commander` still accepted, plus `any` alias).
- Replaced the rarity dropdown with an always-visible multi-select checkbox list; multiple rarity params (or comma-separated codes) are ORed on SQLite and Elasticsearch and preserved in pagination.
- `uv run pytest` → **103 passed**.
