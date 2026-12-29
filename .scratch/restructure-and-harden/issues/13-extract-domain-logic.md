# 13: Move pure logic into `domain/` with unit tests

**What to build:** Move functions that need no database, Flask or network into `magic_collector/domain/`, with direct unit tests. `app.py` keeps working through imports.

**Blocked by:** 11

**Status:** done

**Requirements:** Spec §Architecture

## Acceptance criteria

- [x] Modules: `card_names.py`, `search_text.py` (moved), `mana.py` (`parse_mana_cost`, mana symbol parsing, colour order), `pricing.py` (`price_from_json`, `resolve_card_price`), `sorting.py` (`sort_collection`, `sort_binder_cards`, collector key), `decklist.py` (`parse_decklist_text`, `parse_bulk_add_line`), `deck_rules.py` (format expectations, warnings logic split from DB access, grouping, curve)
- [x] Where a function took a `cursor`, split it into a pure part (in `domain/`) and a data-loading part (stays in `app.py` until ticket 16+)
- [x] `domain/` imports nothing from Flask, SQLAlchemy, sqlite3 or requests (test enforces it)
- [x] Unit tests in `tests/domain/` for each module; mypy strict passes on `domain/`; public functions have docstrings (ruff `D` on `domain/`)
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

- Already in `domain/` (ticket 11 pass): `card_names`, `search_text`, and the 24 h price rule in `pricing`. `legacy.py` still holds the rest.
- Done: `jsonfields.py` added for `parse_optional`. `sort_collection` and `parse_mana_cost` had no caller in `legacy.py` (dead code), so they were deleted instead of moved (a deviation from the module list above); `parse_optional` is now `parse_json_or_none`. Cursor splits: `price_with_fallback` -> `price_from_twins`, `compute_deck_warnings` -> `build_card_info` + `deck_warnings`, `deck_color_letters` -> `color_letters_from_identities`, `get_stored_deck_formats` -> `order_formats`.
