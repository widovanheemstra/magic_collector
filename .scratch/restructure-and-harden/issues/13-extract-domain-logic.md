# 13: Move pure logic into `domain/` with unit tests

**What to build:** Move functions that need no database, Flask or network into `magic_collector/domain/`, with direct unit tests. `app.py` keeps working through imports.

**Blocked by:** 11

**Status:** ready-for-agent

**Requirements:** Spec §Architecture

## Acceptance criteria

- [ ] Modules: `card_names.py`, `search_text.py` (moved), `mana.py` (`parse_mana_cost`, mana symbol parsing, colour order), `pricing.py` (`price_from_json`, `resolve_card_price`), `sorting.py` (`sort_collection`, `sort_binder_cards`, collector key), `decklist.py` (`parse_decklist_text`, `parse_bulk_add_line`), `deck_rules.py` (format expectations, warnings logic split from DB access, grouping, curve)
- [ ] Where a function took a `cursor`, split it into a pure part (in `domain/`) and a data-loading part (stays in `app.py` until ticket 16+)
- [ ] `domain/` imports nothing from Flask, SQLAlchemy, sqlite3 or requests (test enforces it)
- [ ] Unit tests in `tests/domain/` for each module; mypy strict passes on `domain/`; public functions have docstrings (ruff `D` on `domain/`)
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments


- Ticket 02 added `price_freshness.py` at the repo root (pure 24 h rule helpers; the package does not exist until ticket 11). Move it to `domain/pricing.py`, keeping `prices_to_store` (which takes a cursor) in the repository/service layer.
