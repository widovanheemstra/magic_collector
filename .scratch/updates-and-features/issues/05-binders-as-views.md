# 05: Binders as views over the pool

**What to build:** A binder shows exactly what it selects from the pool — each card displays its pool quantity, "remove from binder" only removes membership (ownership never changes), and the quantity steppers on a binder page edit the pool, with separate non-foil and foil steppers. Cards referenced by binders are never stored or counted twice.

**Blocked by:** 04 (Single-pool migration & storage)

**Status:** done

- [x] Binder pages display the pool quantity (and foil/non-foil split) for each card
- [x] "Remove from binder" removes membership only; the card remains in My Collection with its quantity unchanged
- [x] Removing a card from every binder does not remove it from the pool
- [x] Quantity steppers (non-foil and foil) on a binder page change the pool quantity and are reflected everywhere immediately
- [x] Sidebar binder badges and collection totals read from the pool
- [x] Creating a custom binder and hand-picking cards into it works without creating duplicate ownership rows
- [x] Tests cover: remove-vs-stepper semantics, foil split preservation, no double counting across binders


## Comments

### 2026-12-28 — completed

- Added membership-only binder routes: `POST /collection_groups/<id>/cards/add` (requires the card to be owned in the pool) and `POST /collection_groups/<id>/cards/remove`; both reject My Collection / non-binder targets with 400.
- Binder page (`group_detail.html` / `_card_tile.html`) shows pool non-foil/foil quantities and a "Remove from binder" control on each card (grid tile and list row). Removing updates membership only and leaves My Collection untouched.
- Card detail now lists custom binders with membership toggles (hand-pick owned cards into/out of binders without changing pool quantities).
- Sidebar binder badges and collection totals read from the pool; steppers on binder pages call `/update_collection_quantity` and update the pool only.
- Tests: `tests/test_binder_views.py` (12 tests) cover remove-vs-pool semantics, removing from every binder, unowned add rejected, foil split preservation, stepper reflection, sidebar/totals from pool, and hand-picking without duplicate ownership rows.
- `uv run pytest` → **66 passed**.
- Unblocks: 06 (already unblocked by 04), 08 still needs 06+07.

### 2026-12-28 — review fixes

- Add route now reuses `get_collection_totals` instead of raw SQL; `_is_custom_binder` now also requires `set_code IS NULL` (rejects set groups, matching its docstring).
- `add_binder_membership` / `remove_binder_membership` are side-effect-symmetric; routes call `_touch_group` once.
- Tests now use `seed`/`db` fixtures instead of raw SQL setup and the shared connection; added foil-stepper and remove-preserves-foil-split coverage; renamed the My Collection rejection test; fixed misleading comment.
- `uv run pytest` → **66 passed**.
