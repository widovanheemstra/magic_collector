# 04: Single-pool migration & storage

**What to build:** After this ticket, My Collection is the single pool of owned cards: the only place ownership and foil/non-foil quantities are recorded. Existing binder and set-group quantity rows are folded into the pool by summing duplicates, nothing is lost, and totals/collection value become correct by construction. "Add set to collection" writes straight to the pool, and the sets-covered list on the Collection page is derived from the pool.

**Blocked by:** 01 (Test harness)

**Status:** done

- [x] The schema initializer performs a one-time migration that folds all binder and set-group quantity rows into My Collection, summing duplicates (a card in two binders with 1 copy each → 2 in the pool), preserving the foil/non-foil split
- [x] Migration is idempotent — running it twice does not double anything
- [x] The real database is backed up before first migration (documented step for the user)
- [x] Adding cards to the collection always writes the pool
- [x] "Add set to collection" writes the pool; set groups are no longer storage
- [x] The sets-covered list on the Collection page is derived from the pool (a set appears exactly when the pool holds cards from it)
- [x] Collection totals and value are computed from the pool only; no code path sums across groups anymore
- [x] Tests seed multi-binder duplicates and assert the summed pool result, foil split intact
- [x] GLOSSARY/ADR 0001 remain consistent with the shipped behavior

## Comments

### 2026-12-28 — completed

- Commit: `743e5d8` (migration, pool storage, binder membership, routes, tests, README backup step).
- Schema: `user_collection` is now the single pool (`UNIQUE(card_id, is_foil)`, no `group_id`); new `binder_cards` stores membership only; `collection_groups` holds binders and the default My Collection, and set-group rows are removed by the migration.
- Migration runs inside `init_db()` when the legacy `user_collection` still has `group_id`: it saves custom-binder membership, folds every pool/binder/set-group row into the pool by `SUM(quantity)` per `(card_id, is_foil)`, then drops the legacy table. The rebuilt table has no `group_id`, so a second run is a no-op.
- Routes: `/add_to_collection`, `/bulk_add`, `/add_set_to_collection`, `/deck/<id>/add_to_collection` and `/update_collection_quantity` all write the pool (binder targets also record membership); deleting a binder removes membership only; the Collection totals, binder grid, By-set (sets covered) table, sidebar badges and binder pages all read the pool.
- `templates/cards.html` no longer navigates to a set group after "Add set to collection"; it reloads the set page with updated owned counts.
- README documents backing up `magic_collector.db` before the first migration.
- `uv run pytest` → **52 passed**; verification of the migration ran against a throwaway copy only.
### 2026-12-28 — review fixes

- Commit `5a736af`: card-detail "Add a copy" now posts to `/add_to_collection` (increments the pool and adds binder membership instead of overwriting to 1); `/update_collection_quantity` edits the pool only and never adds/removes binder membership (fixes the zero-quantity delete branch); `/deck/<id>/add_to_collection` ensures at least the deck's pool quantity without double-counting repeats; `clear_collection` clears binder membership too; migration ignores zero-quantity legacy rows for membership; binder stats/value queries share helpers; removed stale `group_*_qty` response fields; stale docstrings updated.
- Extended tests: three-binder duplicate sum, zero-quantity legacy membership excluded, card-detail add-to-binder increment, quantity edit membership neutrality, deck add idempotency, clear collection clears memberships.
- `uv run pytest` → **54 passed**.
