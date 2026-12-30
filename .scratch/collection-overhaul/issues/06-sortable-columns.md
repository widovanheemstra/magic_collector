# 06: Sortable "By" table columns

**What to build:** Every column header except the icon column is a link that cycles Ascending → Descending → Clear (`?sort=<column>&dir=asc|desc`; no `sort` = default order), keeping `by=`. Headers show ▲, ▼ or ⇅. Clear returns the perspective's default order (Set: most owned first; others: domain order). Changing the perspective resets the sort. A pure sort helper in `domain/`; invalid values fall back to the default. Works without JS.

**Blocked by:** 05

**Status:** done

- [x] Header links compute the next state of the cycle
- [x] Sort by each column in each perspective (text, date, numeric)
- [x] Invalid `sort`/`dir` fall back to the default order
- [x] Perspective dropdown links drop `sort`/`dir`
- [x] Domain tests for the sort helper; web tests for the headers
- [x] AGENTS.md "Collection perspectives" note updated

## Comments

### 2026-12-30 — completed

- `domain/sorting.py`: `breakdown_columns(perspective)` (set: name, released, owned, value; others: name, cards, value), `parse_breakdown_sort` (invalid → default order), `next_breakdown_sort` (asc → desc → cleared) and `sort_breakdown_rows` (stable, so ties keep the default order). Owned sorts by the share of the set owned, then the owned count; Cards by unique, then copies; Name case-insensitive.
- `services/collection.overview()` takes `sort` and `direction`; the blueprint builds `sort_headers` (state + link per column, keeping `by` and `binders=all`). The perspective dropdown links carry no sort, so changing perspective resets it.
- `collection.html`: a `sort_th` macro renders each header as a link with ⇅ / ▲ / ▼, `aria-sort` and an `aria-label` naming the next state. The old "· most owned ▾" hint is gone (⇅ means default order).
- Tests: `tests/domain/test_sorting.py` (5 new) and `tests/web/test_collection_perspectives.py` (6 new).
- `uv run pytest --cov` → 683 passed; ruff, mypy (baseline and strict) clean. Browser check by the owner still to do.
