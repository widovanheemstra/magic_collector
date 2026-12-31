# 07: Warnings and deck actions in the Svelte builder

**What to build:** The new builder does everything else the old builder does: the deck warnings update after each change, the format preview works in the edit deck modal, and the edit modal saves. Paste decklist, export list, "show missing only", add to collection, empty deck and delete deck all work, each with its confirmation where the old builder had one.

- Reuse the existing warnings, update, clear, delete and add-to-collection endpoints. The warning rules stay in the server's deck rules. Pasted decklists are parsed by the server.
- Every write sends the CSRF token. Delete and empty go to the same place as before when they finish.
- Work through the remaining items of the checklist from ticket 02.

**Blocked by:** 05 (Editing the deck list in the Svelte builder)

**Status:** ready-for-agent

- [ ] Every remaining checklist item passes in the new builder, for a saved deck and (where it applies) for a new deck
- [ ] Web tests cover any endpoint that was added or changed, including CSRF and another user's deck
- [ ] Checked in a browser; `uv run pytest --cov`, ruff, mypy and the type check pass

## Comments

### 2026-12-31: implemented, browser check pending

Owner decisions (recorded in `checklist.md`): fix 4.5 (ownership per card name across both zones; "Missing" lists the cards you own too few copies of, "Not found" the unknown ones); Paste list replaces the cards on a saved and a new deck (6.4 fixed); Edit, Paste and Empty update the page in place. A new deck gets grouping, ownership and warnings too, and the old alerts are inline messages.

- Server: the builder view also has each row's `own` and `status`, the groups of every mode, the curve, ownership, checks, warnings, preview, description, colours and the cover with its credit (`domain/deck_rules.deck_ownership` and `deck_checks` are new). A second page block, `deck-builder-options`, holds the formats, group modes, `?group=` and `?missing=`. `POST /update_deck` and `POST /deck/<id>/clear` answer with the view as well (additive). `POST /api/deck/draft_view` takes a `paste` (or a `change`, not both) and a description. `parse_decklist_text` now skips `//` lines and a trailing set code, so an exported list pastes back.
- Client: `DeckOverview.svelte`, `EditDeckModal.svelte`, `PasteListModal.svelte`, `ConfirmModal.svelte`, grouped `ZoneList.svelte`, `lib/export.ts`, `lib/modal.ts`, `postForm` in `lib/requests.ts`, and the deck menu, export and group menu in `DeckBuilder.svelte`. The two-column override from ticket 04 is gone; `app.css` lays out the three columns.
- Not the old behaviour, on purpose: the Edit dialog's cover hint said "Leave blank to keep the current cover", but a blank field removed it. The dialog is filled in with the current cover, and the hint now says that clearing the field removes the cover. A new deck's Edit dialog has no upload (the old one ignored the file without saying so).
- Tests: `tests/web/test_new_deck_builder.py` (the view fields, the options, the extended answers, a paste into another user's deck), `tests/domain/test_deck_rules.py` and `test_decklist.py`, and `tests/js/deck-builder/export.test.ts` and `format.test.ts`. CSRF and ownership for `/update_deck`, `clear`, `add_to_collection` and `delete_deck` were already covered (`test_deck_builder.py`, `test_ownership.py`).
- Browser: `browser-check/check_07.py` for the owner to run (Scryfall answers in-process with 404). Not covered: a cover upload in the browser (web tests cover the route), and the lucide icons the old buttons had (the new builder uses text).
