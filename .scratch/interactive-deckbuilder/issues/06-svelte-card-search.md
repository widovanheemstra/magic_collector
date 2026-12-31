# 06: Card search panels in the Svelte builder

**What to build:** In the new builder you can find cards and add them to the deck as in the old builder: quick search with its scope choice, the card-name autocomplete, and the advanced search form with its results and reset. You can add a card from either results list to the main deck or the sideboard.

- Reuse the existing card search and deck advanced search endpoints. Do not add an open card-data API.
- Mana symbols and prices are shown as the server returns them. Full card images are never cropped or altered.
- Work through the matching items of the checklist from ticket 02.

**Blocked by:** 04 (Svelte tracer bullet: the read-only deck list)

**Status:** ready-for-agent

- [ ] Every checklist item for quick search, scope, autocomplete, advanced search and adding from results passes in the new builder
- [ ] Web tests cover any endpoint that was added or changed
- [ ] Checked in a browser; `uv run pytest --cov`, ruff, mypy and the type check pass
- [ ] Carried from ticket 05: on a **new** deck with cards from the search, +, −, ⇄ and × work through `/api/deck/draft_view`, and Save stores the cards (add this to the browser check)
