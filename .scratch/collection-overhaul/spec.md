# Spec: Collection page overhaul — stats, binders section, perspectives, owned-cards page

Status: done (tickets 01–06; owner browser checks pending)
Branch: feature/collection-overhaul

## Problem Statement

The Collection page mixes everything in one flat layout. My Collection appears as one binder among the others although it is the pool itself, not a hand-picked selection. The totals sit in a small subtitle. The filter box claims to search cards, binders and sets at once. The "By set" table has one fixed order and only one way of splitting the pool. I cannot delete several binders at once. The "All cards" toggle shows every owned card unpaginated and without search.

## Solution

Rebuild `/collection` as three sections:

1. **Stats boxes** (shared with the home page): Cards (total · unique), Value, Binders.
2. **Binders**: every binder except My Collection, with a name filter, "New binder", and a select mode for batch delete.
3. **"By ⌄ <perspective>" table**: the pool split by set (default), rarity, card type or color identity, with sortable columns.

Add `/collection/owned`: the advanced search form over a paginated grid of every card in the pool. The grid and the pagination become reusable macros, also used by `/search`.

## User Stories

### Stats

1. As a user, I want the Collection page to open with stats boxes, so that I see the size and value of my collection at a glance.
2. As a user, I want total and unique cards in one box ("1,234 cards · 567 unique"), so that related numbers sit together.
3. As a user, I want the Cards box to open `/collection/owned`, so that the number leads to the cards.
4. As a user, I want the home page to show the same combined box, so that both pages agree.

### Binders section

5. As a user, I want all binders except My Collection grouped under a "Binders" heading, so that the pool is not mistaken for a binder.
6. As a user, I want the 10 most recent binders shown, wrapping onto more rows when the screen is wide, with "View all N binders" beyond that.
7. As a user, I want a "Filter binders by name…" box inside the Binders section that matches binder names only, including binders beyond the first 10.
8. As a user, I want "New binder" in the Binders section header.
9. As a user, I want a "Select" button that turns the binder tiles into selectable tiles, so that I can choose several binders.
10. As a user, I want "Delete N binders" with a confirmation that says my cards stay in my collection, so that I can remove many binders in one action without losing cards.

### "By" table (perspectives)

11. As a user, I want the table heading to read "By ⌄ Set", where the perspective word is a dropdown styled as heading text, so that I can choose Set, Rarity, Card type or Color identity.
12. As a user, I want the chosen perspective in the URL (`?by=`), so that I can bookmark and go Back to it.
13. As a user, in the Set perspective I want the columns icon, Set, Released, Owned (progress) and Value, as today.
14. As a user, in the other perspectives I want the columns icon, Name, Cards (unique · total) and Value; Released and Owned are not shown.
15. As a user, in the Rarity perspective I want rows Common, Uncommon, Rare, Mythic, Special, Bonus, and Land last (basic lands only, counted out of Common), with a colored rarity dot.
16. As a user, in the Card type perspective I want one row per main type (Artifact, Battle, Creature, Enchantment, Instant, Kindred, Land, Planeswalker, Sorcery) plus Other, alphabetical with Other last; a card with several types counts in each, and a note says so.
17. As a user, in the Color identity perspective I want one row per exact combination, ordered by number of colors then WUBRG, with mana symbols and the common name (Colorless, White, …, Azorius, Esper, Four-color (no W), Five-color).
18. As a user, I want only rows for which I own at least one card.
19. As a user, I want every row to open `/collection/owned` with the advanced search prefilled for that row (set, rarity, type, or exact colors).

### Sorting

20. As a user, I want to click a column header (except the icon column) to cycle Ascending → Descending → Clear, so that I can order the table as I like.
21. As a user, I want the header to show ▲, ▼ or a neutral ⇅, so that I see the current order.
22. As a user, I want Clear to return to the perspective's default order: most owned first for Set, the domain order listed above for the others.
23. As a user, I want the sort in the URL (`?sort=&dir=`), and reset when I change the perspective.

### Owned-cards page

24. As a user, I want `/collection/owned` to show the advanced search form above a grid of the cards in my pool, 60 per page, paginated like search.
25. As a user, I want the "My collection only" checkbox hidden there, since the page only shows owned cards.
26. As a user, I want selection mode on that grid (add to binder, add to deck, export, remove from collection).
27. As a user, I want the old My Collection binder URL and the old "All cards" view to lead to `/collection/owned`.

## Implementation Decisions

- **Glossary**: **Group** is retired as a domain term (stays as a code name: `collection_groups`, `group_id`). New term **Perspective**. **Sets covered** is the set perspective. **Rarity** notes the Land tier. See `GLOSSARY.md`.
- **Stats partial**: one Jinja macro (e.g. `_stats.html`) for the stat boxes, used by `index.html` and `collection.html`. The Binders count excludes My Collection.
- **Binders**: `overview()` stops returning My Collection as a binder. The recent limit goes from 5 to 10; the grid wraps.
- **Batch delete**: a new POST route (e.g. `/collection_groups/delete_batch`) takes a list of ids in one `unit_of_work()`. My Collection, missing ids and other users' ids are skipped silently, as single delete does. CSRF and the login guard apply; `test_ownership.py` covers it. The existing single delete stays.
- **Perspective**: `?by=set|rarity|type|color` (default and fallback `set`). Bucketing and ordering rules (type extraction from `type_line`, basic-land-as-Land, color combination names and order) are pure functions in `domain/` with direct tests. The repository returns pool rows; the service buckets them and computes values through `services/pricing.py`.
- **Card type** buckets use the main types of the front type line (before "—"), ignoring supertypes; "Tribal" is read as Kindred. Double-faced cards use both faces' main types.
- **Sorting**: server-side, `?sort=<column>&dir=asc|desc`; no `sort` = default order. A pure sort helper in `domain/` (next to `domain/sorting.py`). Invalid values fall back to the default. Header links compute the next state in the cycle (none → asc → desc → none). Works without JS.
- **Dropdown**: Bootstrap dropdown of plain links, styled so the selected word reads as heading text with a small caret. No custom JS.
- **Row links** go to `/collection/owned` with the advanced-search parameters: `set=<code>`, `rarity=<r>`, `type=<Type>` (Land rarity → `type=Basic Land`; Other → no type filter, best effort), `colors=…&color_mode=exact` (Colorless → `colors=C`).
- **`/collection/owned`**: new route in `web/blueprints/collection.py`, registered before `/collection/<int:group_id>`. Uses `services/search.search_page` with owned forced on server-side regardless of the `owned` parameter. Order is the search order (card name); no new sort control. The form's action points to `/collection/owned`; the owned checkbox is hidden via a template variable.
- **Reusable components**: `_card_grid.html` (macro wrapping `_card_tile.html`, with the link origin as a parameter) and `_pagination.html` (taken out of `search.html`). `/search` switches to both in the same change. Selection mode partial is reused as is.
- **Removals**: the "Binders & sets / All cards" toggle and `view=cards` mode; the subtitle; the old filter behaviour on set rows. `/collection?view=cards` and `/collection/<My Collection id>` redirect to `/collection/owned`. Server-side uses of the default group id (adding to My Collection from card detail, selection mode) stay.
- **Docs**: update `docs/user/` collection guide and `docs/dev/frontend.md` (new macros), plus AGENTS.md lines on collection sorting and the collection surface.

## Testing Decisions

- Web tests through the Flask test client (`tests/web/`): stats boxes, binders section without My Collection, 10-binder limit, batch delete (including other users' ids and My Collection), each perspective's rows and columns, sort parameters and header links, row link targets, `/collection/owned` with owned forced and pagination, redirects.
- Domain tests (`tests/domain/`) for type extraction, Land tier, color combination naming/order and the sort helper.
- `/search` tests keep passing after the macro extraction.
- DOM behaviour (select mode, dropdown look, wrapping grid) checked in a browser by the owner.

## Out of Scope

- A sort control on `/collection/owned` or `/search` results.
- Remembering the perspective in Settings.
- Batch actions on binders other than delete.

## Further Notes

Decided in a grilling session on 2026-12-30.
