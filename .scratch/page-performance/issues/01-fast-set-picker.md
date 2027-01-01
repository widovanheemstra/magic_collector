# 01: Fast set picker, set_code index and page profiling

**What to build:** Bring `/search`, `/collection/owned`, `/deck/<id>` and `/deck/new` from about 2.2 s to under 200 ms server time, and keep them there (ADR 0010). Spec: `../spec.md`.

- `repositories/search.set_picker_rows`: replace the correlated `EXISTS` subquery per set with one `CardSet.code.in_(select(Card.set_code).join(CollectionEntry, ...).where(pool_of(owner)))` subquery that is not correlated. The signature, the `ORDER BY CardSet.name`, the `(code, name or code, owned)` tuples and the `code IS NOT NULL` filter stay the same. It must stay portable SQLAlchemy (no SQLite-only SQL, D10).
- `schema.py`: an index on `cards.set_code`, named like the existing ones (`idx_cards_set_code`), plus an Alembic revision in `migrations/versions/` (autogenerate, then review it). The schema-vs-migration test must pass.
- `scripts/profile_pages.py <path-to-db>`: copies the database to a temporary directory, runs `migrate.upgrade_database` on the copy, builds the app in local-single-user mode from `Settings(_env_file=None, ...)`, and times a warm request to `/search`, `/collection/owned`, `/decks`, `/deck/new` and the first deck's `/deck/<id>` through the test client. It prints the status, ms and KB of each page, marks each page over 200 ms, and exits with a non-zero code when any page is over. It is not collected by pytest (`testpaths`). Document it in `docs/dev/testing.md` (or a performance section of `architecture.md`) and in the AGENTS.md command list.
- Test (in `tests/services/` or `tests/web/test_search.py`): compile the statement of `set_picker_rows`, run `EXPLAIN QUERY PLAN` on it, and assert that `CORRELATED` is not in the plan. Existing set-picker tests (owned flag, anonymous owner, other user's pool) keep passing; add one when the "owned for me, not for another user" case is not covered.

Write the query-plan test first and see it fail.

**Blocked by:** None

**Status:** done

- [x] Query-plan test fails on the old query and passes on the new one
- [x] Set picker output is unchanged: the same owned flags, order and names for the owner, another user and `owner=None`
- [x] `idx_cards_set_code` in `schema.py` and in a reviewed Alembic revision; `magic-collector db upgrade` works on a copy of the real database
- [x] `scripts/profile_pages.py` on a copy of the real database shows every listed page under 200 ms
- [x] ADR 0010 linked from `docs/dev/architecture.md`; the docs list the profiling script
- [x] pytest --cov, ruff, ruff format, mypy (baseline and strict) pass

## Comments

### 2027-01-01 — completed

- `repositories/search.set_picker_statement` builds the picker query with an uncorrelated `CardSet.code IN (set codes of the pool)`; `set_picker_rows` runs it. The query-plan test failed on the old statement (`CORRELATED SCALAR SUBQUERY 1`) and passes on the new one; `test_set_picker_marks_only_the_owners_sets_as_owned` passed before and after (owner, other user, `owner=None`).
- `idx_cards_set_code` in `schema.py` and revision `0006_cards_set_code_index`; upgraded a copy of the real database, and `count(*) WHERE set_code = ?` now uses the index.
- `scripts/profile_pages.py` on a copy of the real database (best of 3, server time): `/` 29 ms, `/search` 30 ms, `/search?card_text=flying&price_min=1` 51 ms, `/collection` 85 ms, `/collection/owned` 21 ms, `/decks` 12 ms, `/deck/new` 34 ms, `/deck/1` 38 ms (before: `/search` 2,400 ms, `/deck/1` 2,480 ms, `/deck/new` 2,235 ms). It uses `db.get_session()`, not `sqlite3.connect`, as `tests/test_db.py` requires.
- Docs: `docs/dev/architecture.md` (Page time budget), `docs/dev/testing.md` (Performance), AGENTS.md command list.
- Checks: 853 tests pass, coverage 93.81%; ruff, ruff format, mypy baseline and strict pass. The `uv run` pre-commit hooks could not run in the agent sandbox (uv cache not writable); the other hooks (gitleaks, whitespace, large files) pass.
