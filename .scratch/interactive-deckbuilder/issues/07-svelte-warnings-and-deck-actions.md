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

### 2026-12-31: review fixes

Two-axis review of f59fc0f. Fixed:
- Leaving the page during a dialog's closing animation could dispose its Bootstrap instance too early and leave the page locked. `lib/modal.ts` now waits for `hidden.bs.modal` while the dialog is still displayed.
- **Show missing only** let go only by its button, and the button goes once nothing is missing. The filter now applies only while something is missing.
- A pasted draft now keeps to the deck limits (2,000 different cards, 100,000 copies of one). Past them it is refused with a 400, so the draft can always be sent back and saved.
- The dialog actions read the deck's id inside the queued request, as card changes do. A new deck's cover changes only once the Edit is taken.
- Errors from Edit, Paste, Empty and Delete show inside the dialog as well as above the list.
- After a paste into a new deck, names not in the catalog are named in a notice: they are looked up on Scryfall at Save. The Paste dialog's hint says the same.
- An empty deck shows no "All cards owned" line.
- One rule each, shared: `deck_preview` (preview image), `image_credit_line` (C9 credit, also used by `_credit.html`), and `OwnStatus` (imported by the response model and `format.ts`). Unknown cards now read "N cards couldn't be found: …" after a paste and after Save alike. `UpdateDeckForm.description` is capped at 5,000 characters, like the draft's.
- Tests: draft paste limits, the cover kept after a paste, no ownership check for an empty deck. `check_07.py` also checks that the filter lets go.

Kept, for the owner to confirm at the browser check (not covered by an owner decision):
- The Edit dialog's cover field is filled in with the current cover. Its hint says that clearing the field removes the cover (the old hint wrongly said a blank field keeps it).
- A new deck's Edit dialog has no upload field. The old one silently ignored the file.
- The format preview works on a new deck too (6.2 said "nothing on a new deck"). This follows the decision that a new deck gets warnings.
- Text instead of lucide icons on the buttons.
- `parse_decklist_text` skips `//` lines and a trailing set code for every caller: the old builder and the deck editor too. Its set-code rule is narrower than the old browser parser's, so a name like "B.F.M. (Big Furry Monster)" stays whole.

### 2026-12-31: browser check, first run

The owner's run of `check_07.py` passed 64 checks and found one real bug. Going back right after a dialog opened left its backdrop over the next page, and it blocked every click. `spa.js` asks Bootstrap to hide open dialogs on leaving, but Bootstrap ignores `hide()` while a dialog is still fading in. That affects every dialog in the app, the old ones too. Fix: `spa.js` closes such a dialog on `shown.bs.modal`. An earlier crash in the script was its own fault: two elements matched the "Format" label.
