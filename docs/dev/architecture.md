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
├── legacy.py            the old single-file app, routes and SQL; being split up (tickets 12-21)
├── domain/              pure code: no Flask, no database, no network
├── repositories/        database reads and writes (history so far)
├── services/            use cases (catalog_sync.upsert_card so far)
├── integrations/        one module per external system (scryfall.py)
├── templates/  static/
scripts/                 one-off scripts (bulk loader, backfill) until ticket 14
tests/                   conftest.py, web/ (HTTP seam), integrations/, js/
app.py                   compatibility shim for `uv run app.py` and `from app import ...`
```

Layers point one way: web -> services -> repositories -> database, and everything may use `domain`. `domain` imports nothing from the other layers.

## App factory

`create_app(settings=None)` builds a `Flask` app, stores the `Settings` in `app.config['SETTINGS']`, configures logging and installs the routes, filters and context processors collected by `legacy.routes`. Tests build their own app with a temporary database; nothing reads the environment at import time.

`create_app` also builds the database engine (`db.init_app`). It logs an error if the database is missing or behind the code; it never migrates. See [database.md](database.md).
