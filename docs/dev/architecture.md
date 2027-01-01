# Architecture

This is the first version. It describes the layout today and where the rest of the plan (`.scratch/restructure-and-harden/proposal.md`) will land.

## Layout

```
src/magic_collector/
├── __init__.py          create_app(settings) -> Flask
├── config.py            Settings (pydantic-settings): the only place that reads the environment
├── logging_config.py    one logging setup
├── cli.py               `magic-collector` command
├── db.py                SQLAlchemy engine, request session, unit_of_work(), get_raw_connection()
├── schema.py            table definitions = Alembic's target metadata
├── migrate.py           `db upgrade` and the startup check
├── migrations/          Alembic environment and revisions (0001_baseline ... 0004_users)
├── models/              ORM models: catalog (sets, cards, history), collection (pool, binders), deck, setting, user
├── web/                 blueprints/ (one per surface, plus site and uploads), validation.py (input parsing helpers),
│                        context.py (current_currency), security.py (secret key, CSRF, safe redirects),
│                        uploads.py (request file -> storage), auth.py (Flask-Login, login guard,
│                        PUBLIC_ENDPOINTS), errors.py, headers.py, limits.py,
│                        static_versions.py (?v=<mtime> on static URLs)
├── storage/             uploads.py: the only code that checks and stores uploaded files (UPLOAD_DIR)
├── domain/              pure code: no Flask, no database, no network (see below)
├── schemas/             Pydantic models: scryfall, requests, responses
├── repositories/        all queries (cards, collection, decks, history, search, settings, tile_images)
├── services/            use cases (catalog, catalog_sync, collection, bulk_add, price_refresh, pricing, card_views, a_prefix_backfill, preferences, database_stats, selection, search, deck_pages, decks, upload_move)
├── integrations/        one module per external system (scryfall.py: typed, validated, rate-limited)
├── templates/  static/  Jinja pages and plain scripts; static/build/ holds the committed deck builder bundle
frontend/deck-builder/   Svelte 5 + TypeScript source of the deck builder (/deck/<id>, /deck/new; ADR 0009)
scripts/                 smoke test and icon generator (the loaders are CLI commands)
tests/                   conftest.py, web/ (HTTP seam), domain/ (unit), integrations/, js/
typings/                 globals.d.ts: types of the browser scripts' shared globals (tsc only)
package.json, tsconfig*.json   dev-only Node tooling: the strict type check of static/js and the deck builder's build (frontend.md)
app.py                   compatibility shim for `uv run app.py` and `from app import ...`
```

Layers point one way: web -> services -> repositories -> database, and everything may use `domain`. `domain` imports nothing from the other layers. `storage/` is infrastructure like `db.py`: `web/uploads.py` and the upload-move service use it.

## The domain package

`domain/` holds the rules that need no database, Flask or network, each with direct unit tests in `tests/domain/`:

| Module | Holds |
|---|---|
| `card_names.py`, `card_images.py`, `search_text.py` | name normalization, image URL rules, symbol-aware search text |
| `jsonfields.py` | `parse_json_or_none` for JSON columns |
| `mana.py` | colour order and names, mana-symbol splitting |
| `pricing.py` | `price_from_json`, `resolve_card_price`, `price_from_twins`, the 24 h refresh rule |
| `sorting.py` | `sort_binder_cards`, collector-number key, the Collection "By" table sort (`breakdown_columns`, `parse_breakdown_sort`, `next_breakdown_sort`, `sort_breakdown_rows`) |
| `perspectives.py` | the Collection page perspectives: rarity tier (basic land = Land), main card types, colour combinations, their names and default order |
| `decklist.py` | `parse_decklist_text`, `parse_bulk_add_line` |
| `deck_rules.py` | format expectations, `deck_warnings`, deck rows and value, grouping, mana curve |

A function that once took a `cursor` is split: the query stays out of `domain/` (in `services/pricing.py` for the twin price lookup; in `services/deck_pages.py` for the deck warnings and colour letters) and hands plain values to the pure function. A test (`tests/domain/test_purity.py`) fails if `domain/` imports Flask, SQLAlchemy, sqlite3 or requests. `domain/` (with `schemas/`, `services/` and `storage/`) is type-checked with the full `mypy --strict` set; its row shapes are `TypedDict`s (`CardView`, `DeckRow`, `DeckGroup`, `CardInfoEntry`, `CurveBucket`), with `Any` kept only for parsed Scryfall JSON, and its public functions need docstrings (ruff `D` (Google style)).

See [scryfall.md](scryfall.md) for the Scryfall client, payload models, limits and the bulk loader.

## App factory

`create_app(settings=None)` builds a `Flask` app, stores the `Settings` in `app.config['SETTINGS']`, configures logging and registers every surface as a blueprint (`web/blueprints/`: accounts, settings, site, catalog, collection, search, selection, decks, uploads) and the template filters (`web/filters.py`). Tests build their own app with a temporary database; nothing reads the environment at import time.

`create_app` also builds the database engine (`db.init_app`). It logs an error if the database is missing or behind the code; it never migrates. See [database.md](database.md).

## Request lifecycle

1. `web/security.py`: the secret key and CSRF check (every POST/PUT/PATCH/DELETE).
2. `web/auth.py`: Flask-Login loads the user from the session (or, in `AUTH_MODE=local-single-user`, the built-in local user). The login guard lets through only `PUBLIC_ENDPOINTS`; others redirect to `/login` (pages) or answer 401 (scripts).
3. `web/limits.py`: rate limits on the Scryfall routes, the public JSON endpoints and login.
4. The blueprint validates input (`schemas/requests.py`), calls a service with `current_owner_id()` (or `viewer_id()` on public pages), and renders or answers JSON. One SQLAlchemy session per request (`db.get_session()`); writes go through `db.unit_of_work()`.
5. `web/errors.py` turns exceptions into safe answers (no internal details); `web/headers.py` adds the CSP and the other security headers.

Owned data is scoped in the repositories: see "Ownership in queries" in [database.md](database.md) and ADR 0007.

**Page time budget (ADR 0010).** Every page answers with its full content, results included, within 200 ms of server time on a real database. It reaches this with fast queries, not with spinners or results fetched after the page. `uv run scripts/profile_pages.py magic_collector.db` times the main pages on a copy of the database and exits with 1 when one is over budget. Run it after a change to a page's queries. A slow query that was fixed keeps a test on its query plan. For example, `tests/services/test_search_service.py` fails when the set picker (`repositories/search.set_picker_statement`) uses a correlated subquery per set again, which made `/search` and the deck builder take 2 s ([ADR 0010](../adr/0010-server-rendered-pages-within-a-time-budget.md)).

## Surfaces

| Surface | Blueprint | Service | Repository |
|---|---|---|---|
| Settings | `settings` | `preferences`, `database_stats` | `settings` |
| Sets, set cards, card detail, home | `catalog` | `catalog`, `catalog_sync` | `cards` |
| Collection, binders, bulk add, price refresh | `collection` | `collection`, `bulk_add`, `price_refresh` | `collection`, `decks` (deck from binder) |
| My Collection (`/collection/owned`) | `collection` | `search` (`owned_cards_page`) | `search` |
| Selection mode | `selection` | `selection` | `collection`, `decks` |
| Decks and the deck builder (a Svelte component on a Jinja page; it reads `deck_pages.builder_view` and every change answers with it) | `decks` | `deck_pages` (reads), `decks` (changes) | `decks`, `cards` |
| Search | `search` | `search` | `search` |
| Accounts | `accounts` | `accounts` | `users` |
| Uploads, favicon, service worker, offline page | `uploads`, `site` | — | `tile_images` |

Endpoint names carry the blueprint prefix (`url_for('catalog.view_sets')`, `url_for('collection.view_collection_group', group_id=...)`).

**The Collection page.** `/collection` (`collection.view_collection`) shows the stat boxes, the Binders section (My Collection is never a tile; `POST /collection_groups/delete` deletes several binders) and the "By" table: `?by=set|rarity|type|color` picks the perspective (`services/collection.breakdown`, rules in `domain/perspectives.py`) and `?sort=&dir=` the order. Its rows link to `/collection/owned`, the pool as the advanced search with owned forced on (`services/search.owned_cards_page`); `/collection/<My Collection id>` and `?view=cards` redirect there.

**The collection rules (ADR 0001).** `services/collection.py` is the one place that knows the pool: quantities per finish, binder membership, and the timestamps of `updated_at`. Selection mode and the deck routes call it. Its functions take a `Session` and never commit; wrap a multi-step write in `db.unit_of_work()`, which commits or rolls back as one.

**JSON columns.** The `cards` columns `colors`, `color_identity`, `legalities`, `games`, `finishes`, `prices`, `related_uris`, `purchase_uris`, `image_uris` and `card_faces` use the `JsonText` type (`schema.py`). The ORM reads them as dicts and lists and writes JSON text. The database column stays `TEXT`, so no migration was needed and rows written earlier read back unchanged. Empty or invalid text reads as `None`. The old " // " card-face text format is no longer read.

## Selection, decks and search

- **Card ids in selection requests** are validated by `schemas/requests.py` (`SelectionRequest`): at most 1000 ids, each matching `^[A-Za-z0-9_-]{1,64}$`. Scryfall UUIDs pass; the stricter UUID format is not enforced because test fixtures use readable ids. Invalid input gets a 400 with `{"errors": [...]}`.
- **Search is portable.** `repositories/search.py` builds SQLAlchemy conditions (case-insensitive via SQLAlchemy `ilike`, which compiles per dialect, instead of relying on SQLite's own `LIKE` case rules) for name, type, sets, rarity, colour and ownership. Card text, abilities and price bounds are applied in Python on the narrowed candidates, so no SQLite-only JSON functions are needed. The `engine` label in API responses comes from the database dialect.
- **Request validation errors** on selection, deck and search routes return 400 with field errors instead of 200 with `success: false`.
- **No network wait under the write lock.** Deck services fetch unknown card names from Scryfall before their first write (`_sync_missing`); `tests/web/test_deck_scryfall_locking.py` probes the database lock on every faked Scryfall request.
