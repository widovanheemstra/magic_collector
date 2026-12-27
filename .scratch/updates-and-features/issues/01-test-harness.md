# 01: Test harness: Flask test-client seam

**What to build:** A working test suite that drives the app end to end — set a throwaway SQLite database via environment, run the schema initializer, seed fixtures, and exercise routes with the Flask test client. This establishes the pattern every later ticket writes tests against. The suite runs green on the current codebase.

**Blocked by:** None (can start immediately)

**Status:** done

- [x] pytest is runnable with the project's tooling (`uv run pytest`) and configured to use a temp database, never the real one
- [x] Fixtures exist to seed: sets, cards, binders (including the default My Collection), quantities with foil/non-foil split, and decks
- [x] At least one route test per major surface proves the pattern (e.g. sets list, collection overview, search, deck view)
- [x] Tests assert external behavior only: status codes, redirect targets, rendered HTML, JSON payloads, database state
- [x] Suite passes green against the current codebase
- [x] The test pattern is documented briefly so following tickets follow it

## Comments

### 2026-12-27 — completed

- Commits: `3893e56` (harness + tests), `46a2e40` (review fixes: dynamic table wipe from `sqlite_master`, glossary renames, route-coverage additions, docs corrections).
- `uv run pytest` → **11 passed**; the real `magic_collector.db` is never touched (import-time guard in `tests/conftest.py`, mtime verified after runs).
- Pattern documented in `Agents.md` > Testing: seam, isolation, seeding (`seed` / `sample_data` / `db` fixtures), per-surface file layout.
- Unblocks: 02, 03, 04, 07, 09.
- Carry-forward: the spec's *secondary seam* (direct unit tests of pure helpers — "A-" normalization, sort/color parsing, price fallback, spec line 127) is still owed to the tickets that own those behaviors (03, 04).
