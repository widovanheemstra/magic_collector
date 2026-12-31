# 05: Editing the deck list in the Svelte builder

**What to build:** In the new builder you can change the deck list as in the old builder: quantity steppers, move a card between main and sideboard, remove a card, switch between the Main and Sideboard tabs, see the totals update, see the unsaved-changes state, rename the deck inline and save. This works for a saved deck and for an unsaved new deck (stored only when saved).

- Reuse the existing card-row, save-draft and rename endpoints where the ADR says so. Every write sends the CSRF token and goes through the deck services. No deck rule exists only in the client.
- Errors are shown to the user with no exception text (see the security doc).
- Work through the matching items of the checklist from ticket 02.

**Blocked by:** 04 (Svelte tracer bullet: the read-only deck list)

**Status:** ready-for-agent

- [ ] Every checklist item for steppers, move, remove, tabs, totals, unsaved-changes state, rename and save passes in the new builder, for a saved deck and for a new deck
- [x] Web tests cover any endpoint that was added or changed, including CSRF and another user's deck
- [ ] Checked in a browser; `uv run pytest --cov`, ruff, mypy and the type check pass

## Comments

### 2026-12-31: implemented, browser check pending

Owner decisions (recorded in `checklist.md`): fix 2.10 and 2.11; store the rename at once, so a saved deck is never unsaved; show errors inline.

- `POST /deck/<id>/cards` and `POST /api/deck/save_draft` answer with the builder view as well (additive). New: `POST /api/deck/draft_view` (private, CSRF, `@limits.public_api`, catalog only, stores nothing), with `domain/deck_rules.apply_card_change` applying a stored deck's rule to a draft's lines. Tests: `tests/web/test_new_deck_builder.py` (changes, moves, removal, unknown cards, malformed body, CSRF, login), `tests/domain/test_deck_rules.py`, `tests/js/deck-builder/changes.test.ts` and `requests.test.ts`. Another user's deck: the card-row and rename routes are already in `test_ownership.py`; `draft_view` takes no deck id.
- Browser: `browser-check/check_05.py` (shared set-up in `harness.py`) for the owner to run. Row buttons on a **new** deck need cards, which only ticket 06's search can add; its check covers them.
