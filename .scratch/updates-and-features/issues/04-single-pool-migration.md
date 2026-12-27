# 04: Single-pool migration & storage

**What to build:** After this ticket, My Collection is the single pool of owned cards: the only place ownership and foil/non-foil quantities are recorded. Existing binder and set-group quantity rows are folded into the pool by summing duplicates, nothing is lost, and totals/collection value become correct by construction. "Add set to collection" writes straight to the pool, and the sets-covered list on the Collection page is derived from the pool.

**Blocked by:** 01 (Test harness)

**Status:** ready-for-agent

- [ ] The schema initializer performs a one-time migration that folds all binder and set-group quantity rows into My Collection, summing duplicates (a card in two binders with 1 copy each → 2 in the pool), preserving the foil/non-foil split
- [ ] Migration is idempotent — running it twice does not double anything
- [ ] The real database is backed up before first migration (documented step for the user)
- [ ] Adding cards to the collection always writes the pool
- [ ] "Add set to collection" writes the pool; set groups are no longer storage
- [ ] The sets-covered list on the Collection page is derived from the pool (a set appears exactly when the pool holds cards from it)
- [ ] Collection totals and value are computed from the pool only; no code path sums across groups anymore
- [ ] Tests seed multi-binder duplicates and assert the summed pool result, foil split intact
- [ ] GLOSSARY/ADR 0001 remain consistent with the shipped behavior
