# 08: Selection mode on search results

**What to build:** Search results get the same selection mode and the same four actions as the set overview — add to collection, add to binder, add to deck, export Arena text — by reusing the selection widget from ticket 06. A user can search, select a batch of results, and act on it in one flow.

**Blocked by:** 06 (Selection mode on set overview), 07 (Search overhaul)

**Status:** ready-for-agent

- [ ] Selection mode appears on the search results grid, using the same reusable widget (no fork of the component)
- [ ] All four actions work from search results with the same contracts as on the set overview (increment into My Collection, binder picker + create-new, deck picker or new prefilled, Arena `.txt` export)
- [ ] Selection state interacts correctly with pagination (documented behavior: selection persists across pages or clears — pick one and test it)
- [ ] Tests cover at least one full action flow from the search page
