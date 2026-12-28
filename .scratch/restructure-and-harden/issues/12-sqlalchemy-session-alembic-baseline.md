# 12: SQLAlchemy engine/session, unit of work and Alembic baseline

**What to build:** Introduce SQLAlchemy and Alembic without rewriting queries yet. During the move, old `sqlite3` code gets its connection from the SQLAlchemy engine (one connection per request), so old and new code never fight over locks (decision D22).

**Blocked by:** 11

**Status:** ready-for-agent

**Requirements:** D4, D10, D22; Spec §Database

## Acceptance criteria

- [ ] `db.py`: engine from `Settings.database_url`, `sessionmaker`, request-scoped session closed in `teardown_appcontext`, `unit_of_work()` context manager (commit on success, rollback on error)
- [ ] SQLite connections set `PRAGMA foreign_keys=ON` and `journal_mode=WAL` via an engine event listener
- [ ] Legacy helpers get their DB-API connection from the same engine/request (`get_raw_connection()`); `sqlite3.connect(DATABASE)` no longer appears outside `db.py`
- [ ] Alembic set up (`alembic.ini`, `migrations/`), revision `0001_baseline` reproduces today's `init_db()` schema exactly; `alembic check` against a fresh baseline DB reports no differences
- [ ] CLI `magic-collector db upgrade`: on a DB with the old tables but no `alembic_version`, it stamps `0001_baseline` (no data change); on an empty DB it runs `upgrade head`
- [ ] `init_db()` and its `ALTER TABLE … except` blocks are removed; the app no longer migrates on startup (it logs a clear error if the DB is behind)
- [ ] Tests create the temp DB with `upgrade head`; a migration test adopts a copy of a pre-Alembic schema built from the old `init_db()` SQL and checks data is untouched
- [ ] `docs/dev/database.md` and `docs/user/installation.md` (upgrade + adopting an existing DB) written
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Notes

Schema changes made by tickets 02, 04 and 05 with `ALTER TABLE` must be part of `0001_baseline` if those tickets are done first (they are).

## Comments

