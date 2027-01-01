# Testing

How to write and run tests. The pattern is in `AGENTS.md` (Testing).

Run everything with `uv run pytest`; one file with `uv run pytest tests/web/test_decks.py`.

## Seams

- **HTTP (main)**: `tests/web/`, one file per surface. The Flask test client drives the app against a throwaway SQLite database. Assert only what a user or script sees: status codes, redirects, HTML, JSON and the resulting rows.
- **Services**: `tests/services/` call a service with the `session` fixture and an `owner`.
- **Domain**: `tests/domain/` test the pure functions in `domain/` directly.
- **Database**: `tests/test_db.py` and `tests/test_migrations.py` call `db` and `migrate` (Alembic baseline, adopting old databases, revision 0005's owner backfill, `schema.py` matching the migrated database).
- **Scryfall**: never called. The `scryfall` fixture fakes `scryfall_client.requests.request`; the rate limiter and back-off are instant.
- **JavaScript**: `tests/js/*.test.mjs` run on Node's built-in runner through `tests/test_spa_js.py` (skipped without `node`). The Svelte deck builder's pure helpers have TypeScript tests in `tests/js/deck-builder/*.test.ts`, run the same way (Node 22.18+ strips the types; older Node skips them). `tests/test_js_typecheck.py` type-checks `static/js/` with the pinned `tsc` and the deck builder with `svelte-check` (skipped without `node` or without `npm ci`; see `frontend.md`, Type checks). DOM behaviour is checked in a browser.

## Fixtures

- `client`: signed in as the test user (`conftest.TEST_USER_ID`, `TEST_USERNAME`, `TEST_PASSWORD`) and sends a CSRF token with every write. `client.login_as(id)` and `client.logout()` switch users.
- `anon_client`: nobody signed in (public pages, the login guard).
- `raw_client`: signed in, but sends no CSRF token (tests of the protection).
- `fresh_db` (autouse): empties every table and recreates the test user and their My Collection.
- `seed`: `seed.set`, `card`, `user`, `binder`, `my_collection`, `quantity`, `deck` (`commanders=` marks main-deck rows as commanders). Owned rows belong to the test user unless you pass `owner=`.
- `sample_data`: two sets, three cards, My Collection and a "Favorites" binder with foil and non-foil copies, and one deck.
- `db`: a sqlite3 connection for asserting rows. `session`: an SQLAlchemy session for service tests. `upload_dir`: an empty upload folder.
- Helpers: `with_scripts(client, url)` returns a page with the source of its scripts; `script_tag(name)` is the start of a page's `<script>` tag (static URLs end in `?v=<mtime>`, so test with `in`); `stat_boxes(html)` returns the Home and Collection stat boxes as `{label: number}`, e.g. `stat_boxes(html)["cards · 3 unique"] == "7"`.

`tests/web/test_accounts.py` requests every route anonymously, and `tests/web/test_ownership.py` aims every owned route at another user's ids: add a new route to `PUBLIC_ENDPOINTS` only when it must be public.

## Performance

CI runs no timing tests, because they are flaky. Check the page time budget (200 ms, [ADR 0010](../adr/0010-server-rendered-pages-within-a-time-budget.md)) by hand with `uv run scripts/profile_pages.py [path/to/db] [--user local] [--budget-ms 200]`. It copies the database to a temporary directory (the original is never written to), upgrades the copy, signs in as the user in local-single-user mode, and prints the best of three server times per page. When you fix a slow query, pin the cause with a test on its `EXPLAIN QUERY PLAN`, as `test_set_picker_runs_no_correlated_subquery_per_set` does.

## Coverage

`uv run pytest --cov` fails below `fail_under` in `pyproject.toml`. CI runs it on every push.

## Type checks

Two mypy runs, both in CI and pre-commit:

```bash
uv run mypy                       # lenient baseline over src/magic_collector
uv run mypy --strict --follow-imports=silent src/magic_collector/domain src/magic_collector/schemas src/magic_collector/services src/magic_collector/storage
```

`--strict` cannot be set per module in mypy (it would leak onto every module), so the pure layers get a second run with the full set, including the global flags (`warn_unused_configs`, `warn_redundant_casts`, `extra_checks`). `--follow-imports=silent` keeps errors in the lenient modules they import (web, repositories, `db.py`) out of that run.
