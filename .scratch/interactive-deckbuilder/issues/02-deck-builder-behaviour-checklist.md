# 02: Write down the current deck builder's behaviour and pin it with tests

**What to build:** A written checklist of everything the current deck builder does, for a saved deck and for an unsaved new deck. It becomes the acceptance checklist for the Svelte rebuild. Every server endpoint the builder calls gets web tests through the Flask test client, so the rebuild cannot quietly change what the server does.

The checklist covers at least these: quantity steppers, moving a card between main and sideboard, remove, the Main/Sideboard tabs, the totals and prices, the unsaved-changes state and Save. Also the unsaved new deck (stored only on save), inline rename, quick card search with scope, advanced search and adding a card from its results, deck warnings and the format preview in the edit modal, the edit deck modal, paste decklist, export list, "show missing only", add to collection, empty deck, delete deck, the card-name autocomplete, and how errors are shown (alerts, reloads).

- Keep the checklist next to the spec in this feature folder. Mark each item as covered by a web test or as browser-only.
- Only add tests. Do not change app behaviour. When a test shows a real bug, report it and do not fix it.
- Every endpoint the builder uses stays private and owner-scoped. Another user's deck id answers like a missing deck (see the ownership tests).

Spec: `../spec.md` (Part 2, step 1).

**Blocked by:** None (can start immediately)

**Status:** done

- [x] The checklist exists and lists every behaviour of the current builder, for a saved deck and for a new deck
- [x] Every endpoint the builder calls has web tests for its success path, its validation errors and another user's deck id
- [x] Each checklist item is marked "web test" or "browser only"
- [x] `uv run pytest --cov` passes

## Comments

### Done (2026-12-31)

- The checklist is `../checklist.md`. It has 7 sections: page, list, add cards, right column, header actions, deck menu, security. It covers a saved deck and a new deck, marks each item "web" or "browser", and ends with the table of routes the builder calls.
- New tests: `tests/web/test_deck_builder.py`, 53 tests. They cover the page data and grouping, the right column, every card-row change (add, set, remove, move, cover, unknown card, field errors, unknown deck), warnings 404, the card picker scopes and the autocomplete, empty, delete, add to collection, the Edit modal and Paste list on `/update_deck`, and save-draft merging. A CSRF refusal test covers each of the 7 builder writes. Routes that were already covered elsewhere are listed in the checklist, not tested again. Another user's deck is covered for every builder route by `test_ownership.py`.
- No app code changed.

Real bugs found (reported, not fixed; details and tests in the checklist):

1. **Paste list on a saved deck always fails** with "Invalid name: Field required". The form sends only the two text areas, with no `deck_id` and no `name` (checklist 6.4). Confirmed against the route.
2. **The add-search autocomplete is always empty.** The page calls `/api/card_names` without `q`, which answers `[]` (3.6). Confirmed against the route.
3. **"All cards owned" when they are not.** The right column's "missing" means "not in the card catalog", but the text says "missing from your collection" (4.5). Confirmed against the route.
4. **The "Leave site?" prompt on add and move** (saved deck): `markDirty()` and then `location.reload()` (2.10). Found by reading; not checked in a browser.
5. **Possible bug:** "+ Main" on a card already in the deck sets its row to 1 instead of adding a copy (note under 3.4). Left to the owner.

Not verified: every "browser" item in the checklist; this ticket ran no browser.
