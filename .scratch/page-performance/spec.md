# Spec: Pages open without waiting

Status: done (ticket 01; follow-ups below stay open)
Branch: feature/page-performance
Decision: [ADR 0010](../../docs/adr/0010-server-rendered-pages-within-a-time-budget.md), every page server-rendered within 200 ms

## Problem

Opening a deck (`/deck/<id>`), a new deck (`/deck/new`) or the advanced search (`/search`, also `/collection/owned`) takes 2.2–2.5 s of server time. `/decks` takes 19 ms. The browser fetches nothing after these pages load, so the whole wait happens before the first byte arrives.

Measured on a copy of the real database (4,172 cards, 1,057 sets, 2,324 collection rows): 2.13 s of each slow page is `repositories/search.set_picker_rows`. For each of the 1,057 sets, it runs a correlated `EXISTS` subquery over the owner's pool, which scans all 2,324 rows every time (`EXPLAIN QUERY PLAN`: `CORRELATED SCALAR SUBQUERY`). Written as a single `code IN (set codes of the pool)` it takes about 10 ms. With that change, the pages take 30–65 ms.

## Solution

1. Rewrite `set_picker_rows` without a correlated subquery: select every set, and get `owned` from a `CardSet.code IN (select Card.set_code ... join pool_of(owner))` query that is not correlated. Keep the signature, the ordering and the `(code, name, owned)` result. `owner=None` owns nothing.
2. Add an index on `cards.set_code` (`schema.py` plus an Alembic revision). It does not speed up the rewritten picker query, but it turns full scans of `cards` into index lookups for the set page (`repositories/cards.py` `count_cards_in_set`, `card_ids_in_set`, the set card list) and the search set filter.
3. Add `scripts/profile_pages.py`, a standalone script like `smoke_scryfall_api.py` that is not collected by pytest. It copies a given database to a temporary directory, builds the app from `Settings(_env_file=None, ...)` in local-single-user mode, requests the main pages through the test client, and prints the time and size of each page, marking every page over the 200 ms budget. The real database is never written to.
4. Add a test that runs `EXPLAIN QUERY PLAN` on the set picker's statement and fails when it contains `CORRELATED`.

## Out of scope (follow-ups)

- **The set picker HTML (about 480 KB per page):** `_advanced_search_form.html` renders all 1,057 sets on `/search` and on the deck builder page. This costs tens of milliseconds today. Look at it again (a `|tojson` block with the options built in JS) only when `profile_pages.py` shows a page over budget because of it.
- **`stored_format_keys`:** it runs a `DISTINCT` scan over the append-only `card_legalities_history` (148k rows, 19 ms today). The table grows with every card store. It is a known cost that grows over time: watch it in `profile_pages.py`.

## Acceptance

- `/search`, `/collection/owned`, `/deck/<id>` and `/deck/new` are under 200 ms server time on a copy of the real database, as shown by `scripts/profile_pages.py`.
- The output of the pages does not change (the set picker's owned flags and order stay the same).
