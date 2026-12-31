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
