# Feature spec: decks search, deck grouping and deck card view

Status: **partially implemented** — grouping (item 2) is implemented on this
branch; the search bar (item 1) and the card view (item 3) are specified only.
Source: user feedback on the Decks section, 2026-10-18.

Three requests, all in the Decks section. Each lists what exists today, what is
requested, and the acceptance criteria.

## 1. Search bar on the decks overview page

**Today.** `/decks` (`templates/decks.html`) renders every deck as a tile in
`mc-decks-grid`. There is no way to filter them; a user with many decks has to
scroll.

**Request.** A search bar on the main decks page, same look and behaviour as the
one on the Collection page, that matches decks by typing part of the name.

**Design.**

- Add the `mc-toolbar` + `mc-search` block used by `templates/collection.html`.
- Client-side filter, no server round-trip: each deck tile carries
  `data-filter-name="{{ d.name|lower }}"`; an `oninput` handler shows/hides
  tiles whose name contains the typed text (case-insensitive substring).
- The "New deck" tile stays visible while searching so the page never becomes
  a dead end.
- A "no decks match" empty state appears when the filter hides every deck.

**Acceptance criteria.**

- Typing `tizz` shows only decks whose name contains `tizz` (any case).
- Clearing the field restores the full grid, in the original order.
- The filter works after in-app (SPA) navigation to `/decks`, not just after a
  full page load.

## 2. Changeable grouping on the deck page

**Status: implemented on this branch.**

**Today.** `/deck/<id>` (`templates/deck_view.html`) always groups the card list
by card type. The header shows `Group: Type`, but it is static text
(`mc-db-tab-extra`), not a control. Grouping is computed once, server-side, by
`group_deck_rows_by_type()` (`app.py`).

**Request.** The grouping must be changeable, e.g. by colour, mana cost, or
card name.

**Design.**

- Replace the static label with a working control offering:
  - **Type** (default, current behaviour),
  - **Color** — single colours in WUBRG order, then Multicoloured, then
    Colourless (lands included), reusing the existing `COLOR_NAMES` buckets and
    the `colors` column of the best printing,
  - **Mana value** — buckets `0, 1, 2, 3, 4, 5, 6, 7+`,
  - **Card name** — alphabetical buckets by first letter (A, B, C …).
- The choice is a URL parameter (`?group=type|color|cmc|name`) so browser
  back/forward and SPA navigation keep it, and the URL stays shareable.
- Server-side: generalize `group_deck_rows_by_type()` into
  `group_deck_rows(rows, mode)`; `get_deck_card_rows()` additionally selects the
  card `colors` so colour grouping needs no extra query.
- Within a group, rows stay sorted by name (existing behaviour).

**Acceptance criteria.**

- Switching grouping regroups both the Main deck and the Sideboard tabs.
- Group headers show a sensible title and a row count for every mode.
- The URL reflects the current grouping; reloading keeps it.
- Cards whose data is missing locally (the "Not found" rows) still appear, in a
  clearly labelled bucket.

## 3. List / card view toggle on the deck page

**Today.** The deck page header shows the word `List` next to the grouping
label, again as static text. The card list is only ever a text table.

**Request.** The list option must offer a card view as well, and that choice
drives the layout of the page.

**Design.**

- Replace the static `List` label with a List / Cards toggle
  (`mc-seg`, the segmented-control pattern of the binder page's Grid/List toggle).
- `?view=list` (default) keeps the current table, including the per-row actions
  (+ / −, move to main/sideboard, remove).
- `?view=cards` renders the same groups as a grid of card images
  (`mc-grid mc-grid-cards`) with a quantity badge and the card name under each
  tile. Main deck and Sideboard remain separate tabs.
- Both views respect the current grouping mode from request 2.
- Card view tiles keep the ownership signal (missing cards are marked, like the
  `is-missing` row treatment in list view).

**Acceptance criteria.**

- The toggle switches layout without a full page reload path breaking the SPA
  router; back/forward restores the previous view.
- In card view every tile shows the card's image (falling back to the deck
  cover placeholder when a printing has no image) and its quantity.
- List view keeps working exactly as before, including the row actions.

## Out of scope (tracked separately)

- The per-row actions and the grouping/toggle controls are only as reliable as
  the deck page script. The script-scoping bug that made them dead
  (`SyntaxError: Identifier 'DECK_ID' has already been declared` on the second
  SPA visit) is fixed on this branch before these features are built.
- "Move to sideboard/main" duplicating the card instead of moving it is a
  server-side bug in `/deck/<id>/cards`, also fixed on this branch first.
