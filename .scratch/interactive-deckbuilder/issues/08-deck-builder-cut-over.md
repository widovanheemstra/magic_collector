# 08: Cut over to the Svelte deck builder and remove the old one

**What to build:** `/deck/<id>` and `/deck/new` open the Svelte builder. The temporary route is gone, and so are the old deck builder page script and the template parts it used. The rest of the app stays server-rendered Jinja with plain JavaScript.

- First check the full checklist from ticket 02 in a browser against the new builder. Remove the old code only after that.
- Update `docs/dev/frontend.md`, `docs/dev/architecture.md` and `AGENTS.md`. They now say "no build step, no framework": describe the one exception and how to build it.
- Write the final report: what was checked in a browser, what was not checked, and any bugs found along the way.

Spec: `../spec.md` (Part 2, step 3, and Done when).

**Blocked by:** 05 (Editing the deck list), 06 (Card search panels), 07 (Warnings and deck actions)

**Status:** done

- [x] Every checklist item passes in a browser on `/deck/<id>` and `/deck/new`
- [x] The old deck builder script and the unused template parts are removed; the temporary route is removed
- [x] The docs and AGENTS.md describe the Svelte builder and its build
- [x] `uv run pytest --cov`, ruff, mypy and the type check pass
- [x] The report says what was not verified

## Comments

### 2026-12-31: done, final report

**What changed.** `/deck/<id>` and `/deck/new` render the Svelte builder (`deck_builder.html`, `deck_pages.builder_page` / `new_builder_page`); Save on a new deck replaces the URL with `/deck/<id>`. Removed: the `/deck/<id>/builder` and `/deck/new/builder` routes, `templates/deck_view.html`, `static/js/pages/deck-view.js`, its typings in `typings/globals.d.ts` (`McNamesResponse` stays for `core.js`), `deck_pages.deck_page` / `new_deck_page` / `color_letters`, `repositories/decks.zone_totals` (unused since ticket 05) and the `.mc-db-add-hint` rule. Tests that read the old page's HTML now read the builder view (`conftest.deck_view`, `page_json`) or were dropped where `test_deck_builder_view.py` (renamed from `test_new_deck_builder.py`) already covers them; the mapping is at the end of `checklist.md`. Docs: `frontend.md`, `architecture.md`, `AGENTS.md`, ADR 0009 (section 5 amended, section 6 marked done).

**Checked in a browser** (the owner ran `browser-check/check_08.py`, no problems): every way into the builder (deck list tile, New deck tile, the sidebar's Deck Builder item and its highlight, `/deck/<id>/edit`, a card's "Back to Deck" and "Used in decks" links), the leave guard on `/deck/new`, both `/builder` routes 404, no page loads `deck-view.js`, no CSP violations or console errors. Then `check_04.py` to `check_07.py` on the real routes: every browser item of the checklist (1.5, 2.1–2.11, 3.1–3.7, 4.1–4.5, 5.1–5.4, 6.1–6.7) with the owner decisions, SPA mount and unmount, dialogs after a round trip and leaving with a dialog open.

**Bug found along the way, fixed** (d6e0aa1): `check_04` saw one more `document` listener after each SPA visit. `spa.js` runs the bundle on every visit, each run brings its own Svelte runtime, and Svelte never removes the capture `reset` listener it adds for form bindings (there since the dialogs of ticket 07), so each visit kept an old runtime alive. The first run now stores its script URL and `start()` as `window.mcDeckBuilder` and later runs call it; a run with another script URL (a new `?v=` after a deploy) reloads the page once, so the old runtime never mounts against the new stylesheet or view (review fix). A harness limit was also fixed in `check_08`: Chromium follows a redirect fulfilled by `page.route` outside the routing, so the `/edit` redirect is checked in-process.

**Not verified:**
- The browser run was on d6e0aa1, before the removal commit (9bff4ae: dead code, one CSS rule, docs) and before the review fixes (the bundle-version reload in `main.ts`, a test helper rename, docstrings). The reload after a deploy is not checked in a browser: it needs two bundle versions in one session.
- A cover upload in the browser (the web tests cover the route; carried from ticket 07).
- The 180 ms search debounce timing itself (ticket 06).
- The reload prompt (`beforeunload`) on a new deck, and the downloaded export file in browsers other than Chromium. Only Chromium was used; no Firefox or Safari, and no phone layout or touch.
- `pre-commit run --all-files` and `pip-audit` (the sandbox blocks their caches); ruff, ruff format, mypy (both), the type check, `pytest --cov` (834 passed, 93.75 %) and a clean rebuild of the bundle passed.

**Left as found, for the owner:**
- The old hint "Or paste a list into the deck to add many at once." is not in the new builder (ticket 06 said it would come back with the paste ticket; it did not).
- Unused before this effort: `repositories/cards.count_cards_named` and the CSS rules `.mc-deck-edited`, `.mc-deck-foot`, `.mc-deck-table`.
- Row buttons show on hover only, so a keyboard cannot reach a row (noted in ticket 07).
- `check_07.py` has one ruff finding (UP031) in `.scratch/`.

### 2026-12-31: review fixes

Two-axis review of 28589a2..9bff4ae. Fixed: `frontend.md` still named the removed `McDeckData` typings; two `deck_pages` docstrings still named the `/builder` routes; `domain/deck_rules.deck_preview` had lost its only test (now `tests/domain/test_deck_rules.py`: skips a row without an image, falls back to the cover); the runtime reuse of d6e0aa1 let the old runtime mount against a new bundle's stylesheet and view after a deploy (now a full reload, see above); the test helper `conftest.deck_view` is `builder_view` (it shared a name with the endpoint) and a forwarding wrapper is gone. Kept: the historical "Today" note in `docs/features/decks-search-and-grouping.md`, and the permanent docs and test comments that point at `.scratch/interactive-deckbuilder/checklist.md` (the checklist is the builder's acceptance list).
