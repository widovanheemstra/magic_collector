# 06: Card search panels in the Svelte builder

**What to build:** In the new builder you can find cards and add them to the deck as in the old builder: quick search with its scope choice, the card-name autocomplete, and the advanced search form with its results and reset. You can add a card from either results list to the main deck or the sideboard.

- Reuse the existing card search and deck advanced search endpoints. Do not add an open card-data API.
- Mana symbols and prices are shown as the server returns them. Full card images are never cropped or altered.
- Work through the matching items of the checklist from ticket 02.

**Blocked by:** 04 (Svelte tracer bullet: the read-only deck list)

**Status:** done

- [x] Every checklist item for quick search, scope, autocomplete, advanced search and adding from results passes in the new builder
- [x] Web tests cover any endpoint that was added or changed
- [x] Checked in a browser; `uv run pytest --cov`, ruff, mypy and the type check pass
- [x] Carried from ticket 05: on a **new** deck with cards from the search, +, −, ⇄ and × work through `/api/deck/draft_view`, and Save stores the cards (add this to the browser check)

## Comments

### 2026-12-31: implemented, browser check pending

Owner decision (recorded in `checklist.md`): **+ Main** / **+ Side** add one copy and the deck updates in place (3.4). 3.6 (the empty autocomplete) is fixed.

- `DeckCardChange.add` (additive, default false): `services/decks.set_card` and `domain/deck_rules.apply_card_change` add the quantity to the row instead of setting it. An add needs quantity ≥ 1 and no `move` (400). No endpoint added; the search endpoints are reused as they are. The builder pages now render the advanced-search modal with its set picker (`deck_pages.set_picker`, made public).
- Client: `AddPanel.svelte`, `SearchResult.svelte`, `AdvancedResults.svelte` (mounted in the modal), `AddButtons.svelte`, `lib/builder-link.ts`, `lib/search.ts`, `addChange` in `lib/changes.ts`, `getJson` in `lib/requests.ts`.
- Tests: `tests/web/test_new_deck_builder.py` (add one copy, add to the other zone, draft add, invalid add, the modal on both routes), `tests/domain/test_deck_rules.py`, `tests/js/deck-builder/search.test.ts` and `changes.test.ts`.
- Browser: `browser-check/check_06.py` for the owner to run. It covers 3.1–3.7 and the boxes carried from ticket 05 (+, −, ⇄, × and Save with cards on a new deck). Not covered: the 180 ms debounce timing itself.

### 2026-12-31: review fixes

Two-axis review of aad954a. Fixed:
- an add never pushes a row past 100,000 copies (`deck_rules.added_quantity`, used by the domain and `set_card`; `MAX_ROW_QUANTITY` shared with the schemas), and in the domain an add of fewer than 1 copy changes nothing. Tests: domain plus web, with the stored rows.
- an add failure shows only in the place where it was pressed (the modal or the notice above the list). The builder's error no longer leaks into the modal.
- `BuilderLink` is a plain class: `busy()` is a function over the builder's state, not a copy kept up to date by an `$effect`.
- the autocomplete names are cleared when the query gets shorter than 2 characters.
- the shared `AddButtons.svelte` replaces two copies of the button pair. ADR 0009's route table notes `add`, and the `/api/card_names` line is updated.
- `check_06.py` also checks the cleared names, and that leaving with the modal open leaves no backdrop.

Kept: the "Added X to the main deck." line in the modal (the deck is behind the modal, so without it the user gets no feedback). The modal markup is still a copy of `deck_view.html`'s until ticket 08 removes the old builder. The hint "Or paste a list…" comes back with the paste ticket.

### 2026-12-31: browser check passed

The owner ran `browser-check/check_06.py` outside the sandbox (after the review fixes in d868453): no problems. Covered: 3.1–3.7 (including the 3.4 decision, one copy more, with no reload or popup, and the repaired autocomplete); the boxes carried from ticket 05 (+, −, ⇄, × and Save with cards on a new deck); one request per advanced search after an SPA round trip; no backdrop left after leaving with the modal open; no failed answers, CSP violations or console errors. Not covered: the 180 ms debounce timing itself.
