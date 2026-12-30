# 05: "By ⌄ <perspective>" table

**What to build:** The table heading (now `#setsHeading` in its own `.mc-section`) reads "By ⌄ Set" with a link-based dropdown styled as heading text: Set, Rarity, Card type, Color identity (`?by=set|rarity|type|color`, default/fallback `set`). Rules in `domain/`:

- Rarity: Common, Uncommon, Rare, Mythic, Special, Bonus, Land (basic lands only, out of Common) last; colored rarity dot.
- Card type: main types of the type line (Artifact, Battle, Creature, Enchantment, Instant, Kindred incl. Tribal, Land, Planeswalker, Sorcery) plus Other; a card counts in each of its types; note under the table.
- Color identity: one row per exact combination, by number of colors then WUBRG; mana symbols and common names (Colorless, White, Azorius, Esper, Four-color (no W), Five-color, …).

Set keeps its columns; the others show icon, Name, Cards (unique · total), Value. Only rows with owned cards. Every row links to `/collection/owned` prefilled (`set=`, `rarity=`, `type=`, `colors=…&color_mode=exact`; Land → `type=Basic Land`).

**Blocked by:** 02, 04

**Status:** done

- [x] Dropdown of links, selected word looks like heading text
- [x] Domain functions for type extraction, Land tier, color naming/order, with `tests/domain/` tests
- [x] Each perspective's rows, columns and default order (web tests)
- [x] Row links open `/collection/owned` with the right filters, Set rows included
- [x] Glossary terms used consistently (Perspective, Sets covered)

## Comments

### 2026-12-30 — decision: Exact colors means exact

The search's Exact color mode was "has at least these colors", so a W+U link also listed Esper and five-color cards. Owner's choice: Exact now means the identity equals the selection, on `/search` and `/collection/owned` (`repositories/search.color_filter_parts`); Any (Commander subset) is unchanged. `RARITIES` in the search also accepts `special` and `bonus` so those rows can link.

### 2026-12-30 — completed

- `domain/perspectives.py`: perspectives and labels, `rarity_tier` (basic land → land), `main_types` (every face, Tribal → Kindred, else Other), `color_key` / `color_name` (all 32 combinations) / `color_order` / `color_symbols`, and the default orders. Tests: `tests/domain/test_perspectives.py`.
- `services/collection.breakdown(session, perspective, currency, owner=)` returns rows with `key`, `name`, `unique`, `total`, `value` and `params` (the owned-page search; None for Other). `overview()` takes the perspective and returns `rows`.
- `/collection?by=`: heading "By ⌄ <label>" as a Bootstrap dropdown of plain links (keeps `binders=all`); Set keeps its columns; the others show icon (rarity dot or mana symbols), name, "N unique · M cards" and value, with a note for Rarity and Card type. Set rows now open `/collection/owned?set=<code>`.
- Tests: `tests/web/test_collection_perspectives.py` (13), search color tests updated to exact semantics.
- `uv run pytest --cov` → 670 passed, 92.9 %; ruff, mypy clean. Browser check by the owner still to do (dropdown look, dots, symbols).
