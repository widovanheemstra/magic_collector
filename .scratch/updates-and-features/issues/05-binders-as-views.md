# 05: Binders as views over the pool

**What to build:** A binder shows exactly what it selects from the pool — each card displays its pool quantity, "remove from binder" only removes membership (ownership never changes), and the quantity steppers on a binder page edit the pool, with separate non-foil and foil steppers. Cards referenced by binders are never stored or counted twice.

**Blocked by:** 04 (Single-pool migration & storage)

**Status:** ready-for-agent

- [ ] Binder pages display the pool quantity (and foil/non-foil split) for each card
- [ ] "Remove from binder" removes membership only; the card remains in My Collection with its quantity unchanged
- [ ] Removing a card from every binder does not remove it from the pool
- [ ] Quantity steppers (non-foil and foil) on a binder page change the pool quantity and are reflected everywhere immediately
- [ ] Sidebar binder badges and collection totals read from the pool
- [ ] Creating a custom binder and hand-picking cards into it works without creating duplicate ownership rows
- [ ] Tests cover: remove-vs-stepper semantics, foil split preservation, no double counting across binders
