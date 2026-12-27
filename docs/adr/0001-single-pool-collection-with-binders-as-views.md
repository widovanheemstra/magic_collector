# Single-pool collection with binders as referencing views

Ownership was previously recorded per group: each binder held its own quantity rows and totals summed across binders, so the same card added to two binders counted twice. We decided that **My Collection is the single pool of owned cards** — the only place foil/non-foil quantities are recorded — and **binders are hand-picked selections that reference pool cards** without copying or double-counting. Set groups likewise stopped being storage: "sets covered" is derived from the pool.

## Considered Options

- **Keep per-binder quantity rows (status quo).** Rejected: double-counting made collection totals and value math wrong by construction, and every quantity change had to reason about which bucket it landed in.
- **Binders as saved queries only.** Rejected for now: hand-picked selection is the natural pair of the multi-select mode added to set/search pages; query-based binders remain possible later without schema change.

## Consequences

- Migration folds all existing binder and set-group rows into My Collection, **summing duplicates** (a card in two binders with 1 copy each becomes 2 in the pool).
- Binder pages show pool quantities; "remove from binder" touches membership only, while quantity steppers edit the pool.
- Any code that treats a group as an owner of quantities (value math, add-to-collection, deck-from-binder flows) must go through the pool helpers instead.
