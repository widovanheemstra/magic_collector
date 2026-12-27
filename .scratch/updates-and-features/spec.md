# Spec: App restructure, single-pool collection, search overhaul, and Deck Builder section

Status: ready-for-agent
Branch: feature/updates-and-features
ADR: docs/adr/0001-single-pool-collection-with-binders-as-views.md

## Problem Statement

The app has grown organically and no longer matches how I think about it. The left menu order does not follow my mental model of the sections. My collection double-counts: the same card added to two binders is counted twice, and set-pinned groups store their own copies of quantities, so totals and collection value are wrong by construction. The Sets page has bugs that break everyday browsing: switching the All/Owned toggle dumps me on the Home page, the hover preview of a large card image stays stuck when I click through to the card detail, and links do not show a pointer cursor even though they are clickable. Advanced search is frustrating: the color pips look grayed out and never show a selected state, there is no colorless option, "My collection only" sits at the end of its row and does not limit the set list, the set picker is a long unsearchable dropdown that only accepts one set, and I cannot search by card type, card text, or abilities the way I can on scryfall.com. Cards whose names carry an "A-" prefix (Kaldheim, M20) show broken prices — deck values and collection values read zero for them — and name lookups (quick-find, deck validation) miss them. Finally, there is no place in the app that presents deck building as its own activity: the deck creation flow is buried, has only a free-text format field, and gives no feedback about whether a deck is playable.

## Solution

Restructure the app into clearly ordered sections — Home, Sets, Collection, Decks, Deck Builder, Advanced search — with quick-find kept at the top of the menu. Convert the collection to a **single-pool model**: My Collection is the only place ownership and quantities are recorded, binders become hand-picked selections that reference pool cards without copying or double-counting, and the sets-covered list is derived from the pool (existing binder and set-group rows are migrated by summing duplicates into the pool). Add a selection mode to the set overview and search results that lets me pick multiple cards and act on them: add to collection, add to binder, add to deck, or export as an Arena-format text file. Overhaul advanced search: always-enabled multi-select color pips with a visible selected state and a colorless symbol, two color modes (exact colors, and Commander colors that fit within the selection), "My collection only" moved to the front of its row with the set list filtered to owned sets when checked, a type-to-filter multi-select set picker, and structured search fields for card name, card text (including symbols), card type, and abilities. Fix the SPA navigation bug so query-parameter links (the All/Owned toggle and search pagination) stay on the current page, dismiss the hover preview on click, and add pointer cursors to clickable rows. Normalize "A-" card names at every ingest path, backfill the affected existing cards by Scryfall id, fall back to the paper twin's price when a card's own prices are null, and verify names as cards are added. Add a Deck Builder menu section that opens the create-deck flow directly, with a format dropdown sourced from stored legality data and non-blocking playability warnings (banned cards, card count, Commander color identity). The AI deck-building wizard is a separate, later effort.

## User Stories

### Structure and navigation

1. As a user, I want the left menu ordered Home → Sets → Collection → Decks → Deck Builder → Advanced search, so that the navigation matches how I think about the app.
2. As a user, I want quick-find kept at the top of the menu directly below the title, so that my fastest path to a card stays where it is.
3. As a user, I want the Add cards button and the footer (currency toggle, Settings) to stay where they are, so that familiar controls do not move while the menu is reorganized.
4. As a mobile user, I want the bottom tab bar to follow the same section order as the left menu, so that the app feels consistent across devices.
5. As a user, I want the menu to highlight the active section after in-app navigation, so that I always know where I am.

### Sets section

6. As a user, I want the Sets section to open a historical list of all sets, so that I can browse the catalog by release.
7. As a user, I want set rows to show a pointer cursor on hover, so that it is obvious they are clickable.
8. As a user, I want the large card preview that appears on hover to disappear as soon as I click the card, so that it does not cover the card detail page I just opened.
9. As a user, I want the All/Owned toggle on a set page to reload that same set page with updated parameters, so that I am never thrown back to Home.
10. As a user, I want search pagination links to keep me on the search page with my filters intact, so that I can page through results without losing my place.
11. As a user, I want to open a set and see all of its cards in an overview, so that I can inspect a set's contents.
12. As a user, I want to click any card in a set overview to reach its detail page, so that I can inspect a single card in depth.
13. As a user, I want to enable a selection mode on the set overview, so that I can pick several cards at once.
14. As a user, I want to select and deselect individual cards (and select-all), so that I can build exactly the batch I want.
15. As a user, I want to add my selected cards to my collection from the set overview, so that I can acquire a batch of cards in one action.
16. As a user, I want a confirmation step before the batch add that shows how many cards will be added and their before/after quantities, so that nothing changes silently.
17. As a user, I want adding a card I already own to increment its quantity in the pool, so that "add" always means "one more copy".
18. As a user, I want added cards to go into My Collection as non-foil copies by default, so that foil status stays a deliberate choice I make afterwards.
19. As a user, I want to add my selected cards to a binder by picking an existing binder or creating a new one named on the spot, so that I can sort a batch into a themed selection immediately.
20. As a user, I want to add my selected cards to a deck — choosing an existing deck or creating a new one prefilled with the selection — so that I can turn a browse into a decklist.
21. As a user, I want to export my selection as a text file in Arena format (one `quantity card name` line per card), so that I can paste it straight into MTG Arena.
22. As a user, I want the same selection mode and the same four actions on search results, so that I can act on a search the same way I act on a set.

### Collection section

23. As a user, I want the Collection main page to offer a binders-and-sets-covered view and an all-cards view, so that I can see my collection grouped or flat.
24. As a user, I want My Collection to hold every card I own after migration, so that there is exactly one source of truth for ownership.
25. As a user, I want cards that existed in several binders before the migration to be summed into the pool, so that no owned copy is lost or double-counted after the change.
26. As a user, I want cards that existed in set groups before the migration to be folded into the pool the same way, so that the migration has one consistent rule.
27. As a user, I want binders to reference pool cards rather than store copies, so that a card in three binders still counts once.
28. As a user, I want a binder page to show the pool quantity of each card, so that what I see everywhere agrees with what I own.
29. As a user, I want "remove from binder" to remove only membership, so that removing a card from a binder never changes what I own.
30. As a user, I want quantity steppers on a binder page to change the pool quantity, so that correcting a count works from wherever I notice it.
31. As a user, I want separate non-foil and foil steppers everywhere quantities can be changed, so that I can shift how many of my copies are foil.
32. As a user, I want custom binders I create to be hand-picked selections with a name I choose, so that I can curate themed lists.
33. As a user, I want the sets-covered list on the Collection page to be derived from the pool, so that a set appears there exactly when I own cards from it.
34. As a user, I want clicking a set in the sets-covered list to open that set's overview with the Owned selector active, so that I see only the cards I own from it.
35. As a user, I want clicking a card in a binder or in the all-cards view to open its detail page, so that inspection is one click away from anywhere.

### Decks section

36. As a user, I want the Decks section to keep listing all my decks with their format, card count, and value, so that my existing workflow is untouched.
37. As a user, I want to open a deck from the list and reach its detail page as before, so that deck inspection keeps working.

### Deck Builder section

38. As a user, I want a Deck Builder menu item that opens the create-new-deck flow directly, so that building starts in one click.
39. As a user, I want the deck format to be a dropdown of formats drawn from the legality data the app already stores, so that I pick from real formats instead of typing free text.
40. As a user, I want a warning when a deck contains a card banned in the selected format, so that I notice playability problems while I build.
41. As a user, I want a warning when a deck's card count does not match the selected format's expectation, so that I know how far from legal I am.
42. As a user, I want a warning when a Commander deck includes cards outside the commander's color identity, so that I catch identity violations early.
43. As a user, I want warnings to be non-blocking — I can save any deck at any time — so that the builder never fights me mid-build.
44. As a user, I want to edit an existing deck from its detail page as before, so that the edit flow keeps working.

### Advanced search

45. As a user, I want the color pips to show a clear selected state, so that I can see which colors I have picked.
46. As a user, I want color selection to work as a multi-select at any time, so that I am never blocked from combining colors.
47. As a user, I want a colorless symbol alongside WUBRG, so that I can search colorless cards.
48. As a user, I want a color mode toggle — "Colors" (exact match) and "Commander colors" (fits within the selection) — so that I can search both "is this color" and "can a deck of these colors play it".
49. As a user, I want "My collection only" moved to the front of its row, so that it reads as the primary filter of that row.
50. As a user, I want the set selection to list only sets in my collection when "My collection only" is checked, so that the set choices are always relevant.
51. As a user, I want to type part of a set name to filter the set list interactively, so that I am not scrolling a long dropdown.
52. As a user, I want to select multiple sets at once, so that I can search across a chosen group of sets.
53. As a user, I want a structured search field for card name, so that I can search names precisely without free-text guesswork.
54. As a user, I want a structured search field for card text including symbol-aware matching, so that I can find cards by what they say.
55. As a user, I want a structured search field for card type, so that I can find all creatures, instants, artifacts, and so on.
56. As a user, I want a structured search field for specific abilities, so that I can find cards by keyword abilities.
57. As a user, I want the existing rarity, mana-value, and price-range filters to keep working alongside the new fields, so that nothing I rely on disappears.

### Data quality ("A-" cards)

58. As a user, I want cards whose Scryfall names carry an "A-" prefix stored under their normalized names, so that every name-based lookup finds them.
59. As a user, I want the existing affected cards backfilled by re-fetching their data by Scryfall id, so that their prices and names are corrected without re-importing sets.
60. As a user, I want a card with no price of its own to fall back to its paper twin's price, so that collection and deck values never read zero for it.
61. As a user, I want the card-adding process to verify and normalize names as cards are stored, so that the problem cannot come back through any ingest path.
62. As a user, I want quick-find, deck value calculations, and deck validation to resolve these cards by name after the fix, so that the whole app agrees on their names.

## Implementation Decisions

- **Single-pool model** per ADR 0001: My Collection is the sole owner of foil/non-foil quantities; binders store membership (which cards) only; the sets-covered list is derived from the pool. Existing per-group quantity rows are migrated by folding every binder's and set group's rows into My Collection, **summing duplicates** (a card in two binders with one copy each becomes two copies in the pool). Set groups stop being storage entirely; "Add set to collection" writes straight to the pool.
- **Binder semantics**: binder pages display pool quantities; "remove from binder" edits membership only; quantity steppers (non-foil and foil) edit the pool through the existing collection helpers, never raw SQL. The migration must not lose foil/non-foil distinction.
- **Selection mode**: a single reusable template partial (checkbox overlay + action bar) used by both the set overview and search results. Actions and their contracts:
  - *Add to collection*: target My Collection, quantity 1 non-foil per card, increments existing quantities; a confirmation step shows count and before/after quantities.
  - *Add to binder*: picker of existing binders plus "create new binder" (name entered inline, selection becomes its first members).
  - *Add to deck*: picker of existing decks plus "create new deck" prefilled with the selection.
  - *Export*: downloads a `.txt` file, one `<quantity> <card name>` line per selected card (Arena format).
- **Advanced search**:
  - Color pips become a true multi-select with a visible checked state, including a new colorless option; server-side color validation accepts `C`.
  - Two color modes: exact color identity (AND semantics, as today) and Commander colors (card's identity is a subset of the selection). Mode is a parameter on the search request.
  - "My collection only" moves to the front of its row; when active, the set list is restricted to sets present in the pool.
  - Set selection becomes a type-to-filter, multi-select widget; multiple selected sets are ANDed/ORed as multiple set codes in the query.
  - New structured fields — card name, card text (symbol-aware), card type, abilities — are composed into the query on both search backends (Elasticsearch when available and not owned-only, SQLite otherwise; the existing rule that owned-only forces SQLite stays).
  - A Scryfall query-syntax passthrough mode is explicitly deferred.
- **SPA navigation fix**: query-only hrefs are resolved against the current page's path instead of the origin, so `?owned=1`-style links reload the current page with parameters. This fixes the All/Owned toggle and search pagination together.
- **Hover preview**: dismissed when a card link is clicked, not only on mouse-out. Clickable set rows and card tiles get a pointer cursor.
- **Menu restructure**: section order applied in the shared sidebar and mobile tab-bar templates, with the nav-active mapping updated to match; quick-find, Add cards, and footer stay in place.
- **Deck Builder**: the Deck Builder menu item routes to the create-deck flow; the deck format field becomes a dropdown whose options come from the stored per-format legality data; warnings (banned card, card count, Commander color identity) are computed server-side and rendered non-blockingly; saving is never rejected on legality grounds.
- **"A-" normalization**: strip the `A-` prefix from card names at every ingest path (single-card store, set bulk store, and both bulk loader scripts), including each face of double-faced cards; one-time backfill re-fetches the affected rows by Scryfall id; price resolution falls back to the normalized twin's name when a card's own prices are null; name verification is part of the add-card process.
- **Schema changes** follow the existing convention: additive, wrapped in try/except inside the schema initializer. Migration of existing quantity rows runs as part of that initializer so it executes once.
- **Tracker**: work is tracked as local markdown files under `.scratch/updates-and-features/` (config in docs/agents/issue-tracker.md).

## Testing Decisions

- **Primary seam**: the Flask test client against a throwaway SQLite database — set the database path via environment, run the schema initializer, seed fixtures, and drive routes end to end. This is the highest seam in the app and covers routes, redirects, template output, JSON APIs, and the migration in one place. Tests assert **external behavior only**: response status, redirect targets, rendered HTML content, JSON payloads, and resulting database state — never internal function calls.
- **Secondary seam**: direct unit tests of pure helpers where route-level tests would be awkward — the "A-" name normalization, collection sort/color parsing, and price resolution with fallback. Keep these few; prefer the test client.
- **Key behaviors the tests must pin down**:
  - Migration sums duplicates across binders and set groups into the pool, preserving foil/non-foil split.
  - Binder removal changes membership only; steppers change pool quantities.
  - The All/Owned toggle and pagination links land on the current page with parameters, not on Home.
  - Color filters accept multi-select including colorless, in both modes, with owned-only restricting the set list.
  - Selection actions produce the right after-state: incremented quantities, new binder/deck contents, correct export lines.
  - Ingesting an "A-" card stores the normalized name; null-price cards resolve to the twin's price.
  - Menu section order appears in rendered navigation.
- **Prior art**: none — the existing script only smoke-tests the external Scryfall API. These tests establish the app's test pattern; run with the project's Python tooling (`uv run pytest`).

## Out of Scope

- **AI deck-building wizard**: separate spec after this one. Uses https://github.com/haziqhilmismail/mtg-deck-building as its reference (MIT; credit the project in the README).
- **Query-based binders** (saved-search binders): the model must not preclude them, but only hand-picked binders ship now.
- **Scryfall query-syntax passthrough** in advanced search: deferred; structured fields ship instead.
- **CSV export variant**: export is Arena-format `.txt` only.
- **Home page redesign**: current Home stays as is.
- **Deck gameplay features** (playtesting, goldfish simulation).
- **Search infrastructure changes**: the optional Elasticsearch setup stays as it is; no new index mappings beyond what the new fields require.
- **GitHub tracker restoration**: `gh` re-authentication, if ever wanted.

## Further Notes

- **Read ADR 0001 before touching collection code** — it records why binders have no quantities of their own; per-group quantity logic anywhere is now a bug.
- `GLOSSARY.md` was updated during design: single-pool Collection, My Collection as sole ownership store, Binder as referencing selection, Sets covered replacing "Set group"; "Custom group" was retired.
- Back up `magic_collector.db` before running the migration the first time; it rewrites ownership rows in place.
- The independent bug fixes (SPA router, color-picker state, hover preview/cursor, "A-" normalization) have no dependencies and can land as the first tickets; everything else follows the dependency chain. Ticket order is decided by blocking edges.
- The reference deck-building repo is Commander-focused, which aligns with the Commander color-identity warning shipped here; broader format intelligence for the AI wizard belongs to that follow-up spec.
