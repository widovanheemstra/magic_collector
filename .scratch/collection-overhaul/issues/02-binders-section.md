# 02: Binders section and page layout

**What to build:** `/collection` becomes: header (title + Update prices), stats, a "Binders" section, then the "By set" table. The Binders section has "New binder", the filter box ("Filter binders by name…", matches binder names only) and the binder tiles without My Collection. Recent limit goes from 5 to 10, wrapping onto more rows on wide screens. The "Binders & sets / All cards" toggle and `view=cards` are removed; `/collection?view=cards` redirects to `/collection/owned` once ticket 04 lands (until then to `/collection`).

**Blocked by:** 01

**Status:** done

- [x] My Collection is not shown as a binder tile
- [x] "Binders" heading with New binder and the filter box inside the section
- [x] Filter matches binder names only, including binders beyond the first 10
- [x] Up to 10 recent binders, wrapping grid, "View all N binders" beyond that
- [x] View toggle and `view=cards` removed
- [x] Docs updated (user collection guide)

## Comments

### 2026-12-30 — completed

- `/collection`: header with only "Update prices"; stats; a `Binders` section (heading, name filter, New binder, tiles); then "By set". The view toggle, the subtitle and the old filter are gone.
- `services/collection.overview()` lost its `view_mode`: it skips My Collection, and the Binders stat is `len(binders)` (the `repositories/collection.binder_count` from ticket 01 is removed again).
- `RECENT_BINDERS = 10` in the blueprint; the `.is-recent` one-row CSS rule is gone, so the grid wraps at 6/5/4/2 columns.
- `?view=cards` redirects to `/collection/owned` (ticket 04 had landed).
- `pages/collection.js`: `filter-binders` filters `#bindersGrid` tiles only and shows "No binders match." when nothing matches.
- Tests: `tests/web/test_collection.py` (layout, My Collection not a tile, 10-limit, View all, empty state, redirect); the ownership test reads `/collection/owned`.
- `uv run pytest --cov` → 609 passed, 92.6 %; ruff, mypy clean. Browser check by the owner still to do.

### 2026-12-30 — owner feedback round 1

- The overview limit is no longer a fixed 10: every binder is rendered and CSS shows two rows (12 / 10 / 8 tiles at 6 / 5 / 4 columns) or three tiles under each other on a phone (1 column). `OVERVIEW_SIZES` in the blueprint feeds `has-more-N` classes so "View all" shows only at widths where tiles are hidden. Filtering adds `.is-filtering`, which lifts the limit.
- The filter and New binder sit together in a tools row under the heading, with space before the tiles. Binders and By set are both `.mc-section` with the same heading markup and the same space above.
