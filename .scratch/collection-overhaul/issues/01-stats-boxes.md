# 01: Shared stats boxes on Home and Collection

**What to build:** A stats macro used by the home page and the top of `/collection`. On Collection: Cards ("N cards · M unique", links to `/collection/owned`), Value, Binders (count, excluding My Collection). The home page switches its two separate Cards/Unique boxes to the combined box. The Collection subtitle is removed.

**Blocked by:** None

**Status:** done

- [x] One macro renders the stat boxes on both pages
- [x] Home shows a combined "cards · unique" box instead of two boxes
- [x] Collection shows Cards, Value and Binders boxes; the subtitle is gone
- [x] Binders count excludes My Collection
- [x] Web tests for both pages

## Comments

### 2026-12-30 — completed

- New `templates/_stats.html` with `stat_box`, `cards_stat` and `value_stat` macros; `index.html` and `collection.html` use them.
- Home: the Collection cards and Unique cards boxes became one box: the total as the big number, "cards · M unique" as its label (Decks and Cards in database stay).
- Collection: the subtitle is gone; Cards, Value and Binders boxes sit under the header. `repositories/collection.binder_count` counts custom binders (My Collection excluded); `overview()` returns it as `binder_count`.
- The Collection Cards box links to the My Collection pool page for now; ticket 04 points it (and the home box, now `/collection`) at `/collection/owned`.
- Tests: `conftest.stat_boxes(html)` parses the boxes; four old subtitle assertions moved to it; new tests in `test_home.py` and `test_collection.py`.
- `uv run pytest --cov` → 586 passed, 92.6 %; ruff, mypy (baseline and strict) clean.
- Browser check of the box layout still to do by the owner.
