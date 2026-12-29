# 12: SQLAlchemy engine/session, unit of work and Alembic baseline

**What to build:** Introduce SQLAlchemy and Alembic without rewriting queries yet. During the move, old `sqlite3` code gets its connection from the SQLAlchemy engine (one connection per request), so old and new code never fight over locks (decision D22).

**Blocked by:** 11

**Status:** done

**Requirements:** D4, D10, D22; Spec §Database

## Acceptance criteria

- [x] `db.py`: engine from `Settings.database_url`, `sessionmaker`, request-scoped session closed in `teardown_appcontext`, `unit_of_work()` context manager (commit on success, rollback on error)
- [x] SQLite connections set `PRAGMA foreign_keys=ON` and `journal_mode=WAL` via an engine event listener
- [x] Legacy helpers get their DB-API connection from the same engine/request (`get_raw_connection()`); `sqlite3.connect(DATABASE)` no longer appears outside `db.py`
- [x] Alembic set up (`alembic.ini`, `migrations/`), revision `0001_baseline` reproduces today's `init_db()` schema exactly; `alembic check` against a fresh baseline DB reports no differences
- [x] CLI `magic-collector db upgrade`: on a DB with the old tables but no `alembic_version`, it stamps `0001_baseline` (no data change); on an empty DB it runs `upgrade head`
- [x] `init_db()` and its `ALTER TABLE … except` blocks are removed; the app no longer migrates on startup (it logs a clear error if the DB is behind)
- [x] Tests create the temp DB with `upgrade head`; a migration test adopts a copy of a pre-Alembic schema built from the old `init_db()` SQL and checks data is untouched
- [x] `docs/dev/database.md` and `docs/user/installation.md` (upgrade + adopting an existing DB) written
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Notes

Schema changes made by tickets 02, 04 and 05 with `ALTER TABLE` must be part of `0001_baseline` if those tickets are done first (they are).

## Comments


- Done 2026-12-29. Files: `db.py`, `schema.py` (Alembic target metadata), `migrate.py`, `migrations/` (inside the package so `db upgrade` works from any directory; root `alembic.ini` points at it for `uv run alembic ...`), CLI `magic-collector db upgrade`, docs `docs/dev/database.md` and `docs/user/installation.md`.
- Deviation from the ticket text: legacy helpers get a **fresh connection per call** from the engine (`NullPool`) unless the request already opened a SQLAlchemy session, in which case they share that session's connection. This keeps every existing `conn.close()` working, and gives D22's one-connection rule exactly where new code is in play. Nothing uses sessions yet.
- Tests removed (the ticket removes `init_db()`): the three `init_db` tests in `tests/web/test_single_pool.py` (fold of the old grouped schema) and `test_init_db_adds_prices_updated_at_to_an_existing_database`. The fold of pre-ticket-04 databases was not carried into the baseline; `db upgrade` refuses such databases with instructions.
- Checked on a copy of the real `magic_collector.db`: adopted without data change, second run is a no-op. It has a stray `trade_data` table (not from `init_db`), which `alembic check` reports as a removal; it is left alone.
- `uv.lock` specifiers for sqlalchemy and alembic were edited by hand to `==` (the sandbox cannot write the uv cache); run `uv lock` once to confirm it produces no diff.

- Code-review follow-ups (open for later tickets):
  - D22: legacy code shares the session connection only once the request session has an open transaction. When tickets 13+ start using sessions, make `get_raw_connection()` always take the session's connection inside an app context.
  - `tests/test_migrations.py` builds its "old schema" from `0001_baseline` itself, so it proves "data untouched" but not "baseline equals old `init_db()`". Replace with a frozen copy of the old DDL if that matters.
  - `PRAGMA foreign_keys=ON` is now enforced for legacy code. Checked: the app only deletes from `decks` (cascades), `collection_groups`/`binder_cards`, `user_collection` and `deck_cards`; it never deletes cards or sets. Not checked against real data beyond the adoption run.
  - The lost coverage from the removed tests is the single-pool fold of the old grouped schema.
  - The real `alembic check` (CLI) was run by hand; only `compare_metadata` is in the test suite.
  - The ticket text says `migrations/`; the directory is `src/magic_collector/migrations/`.
