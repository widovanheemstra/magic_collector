# 06: Selection mode on set overview — all four actions

**What to build:** On a set overview the user can enable selection mode, pick multiple cards (including select-all), and act on the batch with four actions: **add to collection** (confirm step showing count and before/after quantities; increments existing quantities; non-foil qty 1 into My Collection), **add to binder** (picker of existing binders plus create-new with the selection as first members), **add to deck** (picker of existing decks plus create-new prefilled with the selection), and **export** (downloads a `.txt` file, one `<quantity> <card name>` line per card, Arena format). The selection widget is built as a reusable partial.

**Blocked by:** 04 (Single-pool migration & storage)

**Status:** ready-for-agent

- [ ] Selection mode toggles on/off on the set overview; checkboxes appear on cards with select-all
- [ ] The selection survives page interactions within the overview and clears when the mode is turned off
- [ ] Add to collection: confirmation shows how many cards will be added and before/after quantities; owned cards increment by 1; result lands in My Collection as non-foil
- [ ] Add to binder: picker of existing binders + "create new binder" (inline name); the new binder's first members are the selection
- [ ] Add to deck: picker of existing decks + "create new deck" prefilled with the selection
- [ ] Export: downloads `<set>-selection.txt` (or similar) with one `quantity card name` line per selected card
- [ ] The widget is a reusable partial with a documented interface (how a page opts in and supplies callbacks/endpoints)
- [ ] Each action has a test asserting the resulting database state from an external-observable perspective
