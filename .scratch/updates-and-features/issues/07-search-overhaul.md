# 07: Search overhaul — colors, owned-first filters, set picker, structured fields

**What to build:** Advanced search becomes the Scryfall-style tool requested: color pips with a clear selected state, always-enabled multi-select, a colorless symbol, and a mode toggle between exact **Colors** (AND semantics) and **Commander colors** (card's identity fits within the selection). "My collection only" sits at the front of its row, and when checked the set selection lists only sets present in the collection. The set selection is a type-to-filter, multi-select widget. New structured fields search card name, card text (symbol-aware), card type, and specific abilities — composed correctly on both search backends (Elasticsearch when available and not owned-only, SQLite otherwise). Existing rarity, mana-value, and price-range filters keep working.

**Blocked by:** 01 (Test harness)

**Status:** ready-for-agent

- [ ] Color pips show a clear checked/selected state and multi-select works at any time
- [ ] A colorless option exists and is accepted by server-side validation alongside WUBRG
- [ ] Color mode toggle: exact colors (AND) vs Commander colors (identity ⊆ selection); both modes tested against known fixtures
- [ ] "My collection only" is the first control in its row
- [ ] With "My collection only" checked, the set list contains only sets present in the collection
- [ ] Set selection supports typing to filter interactively and selecting multiple sets; multiple sets are honored in the query
- [ ] Structured fields for card name, card text (including symbol-aware matching), card type, and abilities filter results correctly on the SQLite backend
- [ ] The same structured fields work on the Elasticsearch backend when it is available
- [ ] The owned-only rule (forces SQLite) still holds
- [ ] Existing filters (rarity, mana value, price range) and pagination with preserved filter state still work
- [ ] Tests cover each field and mode end to end through the test client
