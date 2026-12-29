# 13: Move pure logic into `domain/` with unit tests

**What to build:** Move functions that need no database, Flask or network into `magic_collector/domain/`, with direct unit tests. `app.py` keeps working through imports.

**Blocked by:** 11

**Status:** done

**Requirements:** Spec §Architecture

## Acceptance criteria

- [x] Modules: `card_names.py`, `search_text.py` (moved), `mana.py` (mana symbol parsing, colour order), `pricing.py` (`price_from_json`, `resolve_card_price`), `sorting.py` (`sort_binder_cards`, collector key); `parse_mana_cost` and `sort_collection` were dead code and were deleted, `decklist.py` (`parse_decklist_text`, `parse_bulk_add_line`), `deck_rules.py` (format expectations, warnings logic split from DB access, grouping, curve)
- [x] Where a function took a `cursor`, split it into a pure part (in `domain/`) and a data-loading part (stays in `app.py` until ticket 16+)
- [x] `domain/` imports nothing from Flask, SQLAlchemy, sqlite3 or requests (test enforces it)
- [x] Unit tests in `tests/domain/` for each module; mypy strict passes on `domain/` (a hand-picked flag subset; the full strict setup moved to ticket 32); public functions have Google-style docstrings (ruff `D`, `convention = "google"`, on `domain/`)
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

- Already in `domain/` (ticket 11 pass): `card_names`, `search_text`, and the 24 h price rule in `pricing`. `legacy.py` still holds the rest.
- Done: `jsonfields.py` added for `parse_optional`. `sort_collection` and `parse_mana_cost` had no caller in `legacy.py` (dead code), so they were deleted instead of moved (a deviation from the module list above); `parse_optional` is now `parse_json_or_none`. Cursor splits: `price_with_fallback` -> `price_from_twins`, `compute_deck_warnings` -> `build_card_info` + `deck_warnings`, `deck_color_letters` -> `color_letters_from_identities`, `get_stored_deck_formats` -> `order_formats`.
- Cursor audit: every `cursor` helper in `legacy.py` was checked. Pure parts moved: `get_deck_value` -> `deck_value`, `get_deck_card_rows` -> `merge_deck_entries` + `build_deck_rows`, `card_dict_from_row` -> `line_total`. The unused `get_card_price` was deleted. The rest (binder membership, collection writes, tile images, selection lookups) are plain SQL with no pure logic to split; they move with tickets 16-21.
- Ruff `D` with `convention = "google"` is on for `domain/`. The first config used a `*.py` ignore glob that also matched `domain/`, so the check silently did nothing; the ignore now lists the top-level files.
