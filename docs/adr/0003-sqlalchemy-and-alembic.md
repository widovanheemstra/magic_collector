# SQLAlchemy 2.0 and Alembic, with models separate from schemas

The app used raw `sqlite3`, an `init_db()` function and `ALTER TABLE … except` blocks. We decided to use **plain SQLAlchemy 2.0** (typed ORM, `select()`) for persistence and **Alembic** for every schema change. **ORM models** (`models/`, persistence) stay separate from **Pydantic schemas** (`schemas/`, validation and transport). SQL stays portable so PostgreSQL can follow SQLite. Spec decisions D4, D10 and D22: [spec](../../.scratch/restructure-and-harden/spec.md).

## Considered Options

- **Flask-SQLAlchemy.** Rejected: services and the CLI must work without a Flask app context. Plain SQLAlchemy needs only a small `db.py` (engine, sessionmaker, request-scoped session, `unit_of_work()`, SQLite PRAGMAs).
- **SQLModel** (one class for model and schema). Rejected: it couples persistence to transport and lags behind SQLAlchemy releases.
- **Keep raw `sqlite3` with a `PRAGMA user_version` migration counter.** Rejected: no path to PostgreSQL, no autogenerate, and the connection and transaction handling was the source of leaks.

## Consequences

- `0001_baseline` reproduces the schema of the old `init_db()`. A new database runs `magic-collector db upgrade`. An old database is adopted by stamping the baseline; its data is untouched. The app never migrates on startup and refuses to run on a database that is behind.
- A test fails when `schema.py` and the migrated database differ.
- New code avoids SQLite-only SQL (`INSERT OR REPLACE`, `GROUP_CONCAT`, SQLite date functions, `PRAGMA` outside `db.py`). Dialect-specific upserts live in one place. Before a PostgreSQL move we need a CI job on PostgreSQL and a SQLite → PostgreSQL copy command; both are parked.
- Legacy code keeps a raw DB-API connection from the engine (one per request) until the surface tickets remove it.
