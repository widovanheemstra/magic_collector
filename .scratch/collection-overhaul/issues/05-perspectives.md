# 05: "By ⌄ <perspective>" table

**What to build:** The table heading (now `#setsHeading` in its own `.mc-section`) reads "By ⌄ Set" with a link-based dropdown styled as heading text: Set, Rarity, Card type, Color identity (`?by=set|rarity|type|color`, default/fallback `set`). Rules in `domain/`:

- Rarity: Common, Uncommon, Rare, Mythic, Special, Bonus, Land (basic lands only, out of Common) last; colored rarity dot.
- Card type: main types of the type line (Artifact, Battle, Creature, Enchantment, Instant, Kindred incl. Tribal, Land, Planeswalker, Sorcery) plus Other; a card counts in each of its types; note under the table.
- Color identity: one row per exact combination, by number of colors then WUBRG; mana symbols and common names (Colorless, White, Azorius, Esper, Four-color (no W), Five-color, …).

Set keeps its columns; the others show icon, Name, Cards (unique · total), Value. Only rows with owned cards. Every row links to `/collection/owned` prefilled (`set=`, `rarity=`, `type=`, `colors=…&color_mode=exact`; Land → `type=Basic Land`).

**Blocked by:** 02, 04

**Status:** ready-for-agent

- [ ] Dropdown of links, selected word looks like heading text
- [ ] Domain functions for type extraction, Land tier, color naming/order, with `tests/domain/` tests
- [ ] Each perspective's rows, columns and default order (web tests)
- [ ] Row links open `/collection/owned` with the right filters, Set rows included
- [ ] Glossary terms used consistently (Perspective, Sets covered)

## Comments
