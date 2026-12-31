# 05: Editing the deck list in the Svelte builder

**What to build:** In the new builder you can change the deck list as in the old builder: quantity steppers, move a card between main and sideboard, remove a card, switch between the Main and Sideboard tabs, see the totals update, see the unsaved-changes state, rename the deck inline and save. This works for a saved deck and for an unsaved new deck (stored only when saved).

- Reuse the existing card-row, save-draft and rename endpoints where the ADR says so. Every write sends the CSRF token and goes through the deck services. No deck rule exists only in the client.
- Errors are shown to the user with no exception text (see the security doc).
- Work through the matching items of the checklist from ticket 02.

**Blocked by:** 04 (Svelte tracer bullet: the read-only deck list)

**Status:** ready-for-agent

- [ ] Every checklist item for steppers, move, remove, tabs, totals, unsaved-changes state, rename and save passes in the new builder, for a saved deck and for a new deck
- [ ] Web tests cover any endpoint that was added or changed, including CSRF and another user's deck
- [ ] Checked in a browser; `uv run pytest --cov`, ruff, mypy and the type check pass
