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
├── migrations/          Alembic environment and revisions (0001_baseline)
├── legacy.py            the old single-file app, routes and SQL; decks, selection and search still here; being split up (tickets 19-21)
├── models/              ORM models: catalog (sets, cards, history), collection (pool, binders), deck, setting
├── web/blueprints/      one blueprint per moved surface (settings, catalog, collection); uploads.py, validation.py
├── domain/              pure code: no Flask, no database, no network (see below)
├── schemas/             Pydantic models: scryfall, requests, responses
├── repositories/        all queries (cards, collection, decks, history, settings)
├── services/            use cases (catalog, catalog_sync, collection, bulk_add, price_refresh, pricing, card_views, a_prefix_backfill, preferences, database_stats)
├── integrations/        one module per external system (scryfall.py: typed, validated, rate-limited)
├── templates/  static/
scripts/                 smoke test and icon generator (the loaders are CLI commands)
tests/                   conftest.py, web/ (HTTP seam), domain/ (unit), integrations/, js/
app.py                   compatibility shim for `uv run app.py` and `from app import ...`
```

Layers point one way: web -> services -> repositories -> database, and everything may use `domain`. `domain` imports nothing from the other layers.

## The domain package

`domain/` holds the rules that need no database, Flask or network, each with direct unit tests in `tests/domain/`:

| Module | Holds |
|---|---|
| `card_names.py`, `card_images.py`, `search_text.py` | name normalization, image URL rules, symbol-aware search text |
| `jsonfields.py` | `parse_json_or_none` for JSON columns |
| `mana.py` | colour order and names, mana-symbol splitting |
| `pricing.py` | `price_from_json`, `resolve_card_price`, `price_from_twins`, the 24 h refresh rule |
| `sorting.py` | `sort_binder_cards`, collector-number key |
| `decklist.py` | `parse_decklist_text`, `parse_bulk_add_line` |
| `deck_rules.py` | format expectations, `deck_warnings`, deck rows and value, grouping, mana curve |

A function that once took a `cursor` is split: the query stays out of `domain/` (in `services/pricing.py` for the twin price lookup; in `legacy.py` for `compute_deck_warnings`, `deck_color_letters`) and hands plain values to the pure function. A test (`tests/domain/test_purity.py`) fails if `domain/` imports Flask, SQLAlchemy, sqlite3 or requests. `domain/` is type-checked with mypy strict flags and its public functions need docstrings (ruff `D` (Google style)).

See [scryfall.md](scryfall.md) for the Scryfall client, payload models, limits and the bulk loader.

## App factory

`create_app(settings=None)` builds a `Flask` app, stores the `Settings` in `app.config['SETTINGS']`, configures logging and registers the moved surfaces as blueprints (`web/blueprints/`: settings, catalog, collection) and installs the routes, filters and context processors still collected by `legacy.routes`. Tests build their own app with a temporary database; nothing reads the environment at import time.

`create_app` also builds the database engine (`db.init_app`). It logs an error if the database is missing or behind the code; it never migrates. See [database.md](database.md).

## Surfaces that have moved

| Surface | Blueprint | Service | Repository |
|---|---|---|---|
| Settings | `settings` | `preferences`, `database_stats` | `settings` |
| Sets, set cards, card detail, home | `catalog` | `catalog`, `catalog_sync` | `cards` |
| Collection, binders, bulk add, price refresh | `collection` | `collection`, `bulk_add`, `price_refresh` | `collection`, `decks` (deck from binder) |

Endpoint names carry the blueprint prefix (`url_for('catalog.view_sets')`, `url_for('collection.view_collection_group', group_id=...)`). URLs did not change.

**The collection rules (ADR 0001).** `services/collection.py` is the one place that knows the pool: quantities per finish, binder membership, and the timestamps of `updated_at`. Selection mode and the deck routes in `legacy.py` call it. Its functions take a `Session` and never commit; wrap a multi-step write in `db.unit_of_work()`, which commits or rolls back as one.

**JSON columns.** The `cards` columns `colors`, `color_identity`, `legalities`, `games`, `finishes`, `prices`, `related_uris`, `purchase_uris`, `image_uris` and `card_faces` use the `JsonText` type (`schema.py`). The ORM reads them as dicts and lists and writes JSON text. The database column stays `TEXT`, so no migration was needed and rows written earlier read back unchanged. Empty or invalid text reads as `None`. The old " // " card-face text format is no longer read.
