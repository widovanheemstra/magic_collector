# 02: Write down the current deck builder's behaviour and pin it with tests

**What to build:** A written checklist of everything the current deck builder does, for a saved deck and for an unsaved new deck. It becomes the acceptance checklist for the Svelte rebuild. Every server endpoint the builder calls gets web tests through the Flask test client, so the rebuild cannot quietly change what the server does.

The checklist covers at least these: quantity steppers, moving a card between main and sideboard, remove, the Main/Sideboard tabs, the totals and prices, the unsaved-changes state and Save. Also the unsaved new deck (stored only on save), inline rename, quick card search with scope, advanced search and adding a card from its results, deck warnings and the format preview in the edit modal, the edit deck modal, paste decklist, export list, "show missing only", add to collection, empty deck, delete deck, the card-name autocomplete, and how errors are shown (alerts, reloads).

- Keep the checklist next to the spec in this feature folder. Mark each item as covered by a web test or as browser-only.
- Only add tests. Do not change app behaviour. When a test shows a real bug, report it and do not fix it.
- Every endpoint the builder uses stays private and owner-scoped. Another user's deck id answers like a missing deck (see the ownership tests).

Spec: `../spec.md` (Part 2, step 1).

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] The checklist exists and lists every behaviour of the current builder, for a saved deck and for a new deck
- [ ] Every endpoint the builder calls has web tests for its success path, its validation errors and another user's deck id
- [ ] Each checklist item is marked "web test" or "browser only"
- [ ] `uv run pytest --cov` passes
