# Database

SQLite, accessed through one SQLAlchemy engine. The schema is owned by Alembic.

## Pieces

| Module | Job |
|---|---|
| `db.py` | Engine from `Settings.database_url`; `get_session()` (one `Session` per app context, closed in `teardown_appcontext`); `unit_of_work()`; `get_raw_connection()` for the A- prefix backfill; `engine_for(url)` for scripts and the CLI |
| `schema.py` | SQLAlchemy `Table` definitions. They are Alembic's target metadata. The catalog and collection surfaces query it through the ORM models (`models/`); decks, selection and search still use raw SQL until tickets 19-21 |
| `migrate.py` | `upgrade_database(url)`, `is_current(url)`; used by the CLI, the startup check and the tests |
| `migrations/` | Alembic environment (`env.py`) and revisions. `alembic.ini` at the repo root only points here for `uv run alembic ...` |

Every SQLite connection sets `PRAGMA foreign_keys=ON` and `PRAGMA journal_mode=WAL` (engine `connect` event). The engine uses `NullPool`: a connection lives from checkout to `close()`.

## One connection per request (decision D22)

Old `sqlite3` code and new SQLAlchemy code must not lock each other out. Rule:

- Legacy helpers call `db.get_raw_connection()`. In a request that has opened a session, it returns that session's own connection (`close()` does nothing). Otherwise it opens a short connection from the engine and `close()` releases it.
- New code uses `db.get_session()` or `with db.unit_of_work() as session:` (commit on success, roll back on error).
- `sqlite3.connect(...)` may only appear in `db.py`. A test scans `src/` and `scripts/` for it.

## Changing the schema

1. Edit the table in `schema.py`.
2. `uv run alembic revision --autogenerate -m "describe the change"`. Review the file: SQLite needs batch mode for most `ALTER`s (`env.py` already enables `render_as_batch`).
3. `uv run pytest`. `tests/test_migrations.py` fails when `schema.py` and the migrated database differ (the same check as `alembic check`).

The app does not migrate on startup. `create_app` logs an error if the database is missing or behind, and `magic-collector run` refuses to start.

## Baseline

`0001_baseline` is the schema the old `init_db()` built, including the `ALTER TABLE` columns (`cards.card_faces`, `cards.prices_updated_at`, `decks.image_url`, `decks.image_card_id`) and the "My Collection" row. The old data migration that folded binder quantities into the single pool (ticket 04) was **not** carried over: databases older than that are refused by `db upgrade` with instructions.

`alembic check` against a database that has other tables (for example a leftover `trade_data` table) reports them as removals. They are not part of the schema and are left alone.

`0002_tile_image_card_id` adds `collection_groups.image_card_id` and backfills it, and `decks.image_card_id`, from the card id in Scryfall image URLs. The tile shows an artist credit when it is set (see `compliance.md`).
