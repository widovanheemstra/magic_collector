# 08: Selection mode on search results

**What to build:** Search results get the same selection mode and the same four actions as the set overview — add to collection, add to binder, add to deck, export Arena text — by reusing the selection widget from ticket 06. A user can search, select a batch of results, and act on it in one flow.

**Blocked by:** 06 (Selection mode on set overview), 07 (Search overhaul)

**Status:** done

- [x] Selection mode appears on the search results grid, using the same reusable widget (no fork of the component)
- [x] All four actions work from search results with the same contracts as on the set overview (increment into My Collection, binder picker + create-new, deck picker or new prefilled, Arena `.txt` export)
- [x] Selection state interacts correctly with pagination (documented behavior: selection persists across pages or clears — pick one and test it)
- [x] Tests cover at least one full action flow from the search page


## Comments

### 2026-12-28 — implemented

- Reused `templates/_selection_mode.html` on `search.html`: results grid got `id="searchResults"`, the shared toolbar partial is included with `selection_container = '#searchResults'`, and the partial is rendered once (no fork).
- Added a per-search selection scope in the search route: a short SHA-1 of the canonical query/filter string (page excluded). **Documented behavior:** selection persists across result pages and is cleared when the query or filters change (the scope key changes, so sessionStorage holds a fresh selection).
- Export from search downloads `selection.txt` (no single set code) with the same Arena lines; collection/binder/deck actions reuse the existing selection endpoints unchanged (increment into My Collection as non-foil, binder picker + create-new, deck picker or new prefilled).
- Tests in `tests/test_selection_mode.py`: shared widget renders on search results, scope is equal across pagination and differs for a different query, and a full flow from search results through collection preview/add, new binder, new deck and export.
- `uv run pytest` → **106 passed**.
