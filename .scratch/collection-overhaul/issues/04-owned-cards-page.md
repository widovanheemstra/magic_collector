# 04: Reusable grid and pagination, and `/collection/owned`

**What to build:** Extract `_card_grid.html` (macro wrapping `_card_tile.html`) and `_pagination.html` (out of `search.html`); `/search` uses both. Add `/collection/owned`: the advanced search form (action `/collection/owned`, owned checkbox hidden) above the grid of pool cards, 60 per page, name order, with selection mode. Owned is forced server-side. `/collection/<My Collection id>` and `/collection?view=cards` redirect here. The Cards stat box links here.

**Blocked by:** 01

**Status:** done

- [x] `_card_grid.html` and `_pagination.html` macros; `/search` uses them and its tests pass
- [x] `/collection/owned` shows only pool cards, whatever the `owned` parameter says
- [x] Search parameters (set, rarity, type, colors/color_mode, …) filter the grid and survive pagination
- [x] Owned checkbox hidden on this page
- [x] Selection mode works on the grid
- [x] Pool quantity steppers on the grid tiles (decided 2026-12-30)
- [x] Both Cards stat boxes (Home and Collection) link to `/collection/owned`
- [x] Old My Collection URL and `view=cards` redirect here
- [x] Route is private; ownership test with another user's pool
- [x] Docs updated (`docs/dev/frontend.md` for the macros, user guide)

## Comments

### 2026-12-30 — decision: steppers on the owned grid

The old My Collection page (`/collection/<id>`) had quantity steppers, binder sort modes, a grid/list toggle and "Make deck". The owner chose: redirect as planned, give the owned grid the steppers, and drop sort, list view and Make deck from the pool page for now (follow-up ticket if wanted).

### 2026-12-30 — completed

- `_card_grid.html` (`card_grid(...)`, with `show_add` / `show_steppers`) and `_pagination.html` (`pagination(...)`); `search.html` uses both.
- `/collection/owned` (`collection.view_owned_cards`) renders `collection_owned.html` from `services/search.owned_cards_page`: the search page with `owned` forced on and an `owned-` selection scope. The form posts to itself; `hide_owned` leaves out "My collection only".
- Steppers moved out of `pages/group-detail.js` into the shared `static/js/quantity-steppers.js` (`mcQuantitySteppers.bind`); the binder page and `pages/collection-owned.js` both bind it.
- `/collection/<My Collection id>` redirects to `/collection/owned` (`services/collection.is_my_collection`). Card detail `?from=owned` links back to it. Both Cards stat boxes link to it; the nav marks it as Collection.
- Tests: new `tests/web/test_collection_owned.py` (12); pool-page assertions in `test_binder_views.py`, `test_a_prefix_cards.py` and `test_legal_footer.py` moved to `/collection/owned`.
- Docs: `docs/dev/frontend.md` (macros, steppers script), `docs/user/features.md`, AGENTS.md.
- `uv run pytest --cov` → 602 passed, 92.6 %; ruff, mypy (baseline and strict) clean.
- Browser check by the owner still to do (steppers next to selection mode, grid look).

### 2026-12-30 — owner feedback round 1

- Steppers and "Open card" sit at the bottom of the image instead of covering it, and are hidden in selection mode (they did not work there).
- Selection mode gets **Remove from collection**: `/api/selection/collection/remove_one` takes one copy of each selected card, non-foil first, else foil (`services/selection.remove_one_from_collection`, via `set_quantity`, so the last copy also leaves binders). Owner's choice: keep **Delete from collection** next to it, on every page with selection mode. Add stays +1 non-foil.
