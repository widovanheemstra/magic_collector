# Frontend

Templates, CSS, JavaScript and the SPA router. There is no build step and no JS framework, **except for the deck builder** on `/deck/<id>` and `/deck/new`: a Svelte component that `npm run build` builds into `static/build/`, and the build is committed (see [Deck builder (Svelte)](#deck-builder-svelte), [ADR 0009](../adr/0009-svelte-deck-builder.md)). The other scripts are type-checked by `tsc`, but the browser gets the same files (see [Type checks](#type-checks)).

## Templates

Server-rendered Jinja2 in `src/magic_collector/templates/`. Every page extends `base.html`. `base.html` holds the sidebar, the `#spaContent` main area, the footer with the Fan Content disclaimer (C7), the tab bar and the "Add cards" modal. Partials start with `_` (`_card_tile.html`, `_selection_mode.html`, `_advanced_search_form.html`, ...).

Reusable macros (import with `{% from "<file>" import <macro> %}`):

- `_card_grid.html`: `card_grid(cards, grid_id, link_from, cols=6, show_add=false, show_steppers=false, link_args={})`, a grid of `_card_tile.html` tiles. Import it `with context` so the tiles see `currency_symbol`. With `show_steppers` the page also loads `js/quantity-steppers.js` and calls `window.mcQuantitySteppers.bind({groupId, onChange})`.
- `_pagination.html`: `pagination(page, total_pages, filters, label)`, the Prev / pages / Next bar; `filters(page=n)` returns the query string of the current filters.
- `_stats.html`: `stat_box(num, label, href)`, `cards_stat(total, unique, href)` and `value_stat(value, currency_symbol)`, the stat boxes of Home and Collection.

`/search` and `/collection/owned` both use the grid, the pagination and `_advanced_search_form.html` (`hide_owned` leaves out "My collection only" on a page that only shows owned cards).

Rules:

- Jinja escapes everything. Never use `|safe` on card data, names or user input.
- No inline JavaScript: no `<script>` with code, no `on*=` attributes and no `javascript:` URLs. A test fails on any of them (`tests/web/test_no_inline_js.py`). This lets the CSP forbid inline scripts (ticket 26).
- Data for a page script goes in a JSON block, always through `|tojson`:

  ```html
  <script type="application/json" id="card-data">{{ {"card_id": card.id}|tojson }}</script>
  <script defer src="{{ url_for('static', filename='js/pages/card-detail.js') }}"></script>
  ```

  The script reads it with `window.mcPageData('card-data')`. Small values can also be `data-*` attributes. The display currency symbol is on `<body data-currency-symbol>` (`window.mcCurrencySymbol()`).
- Buttons and inputs name an action instead of an inline handler: `data-action="name"` (click), `data-input-action="name"` (input) or `data-change-action="name"` (change). Use extra `data-*` attributes for arguments. The page script registers `window.mcActions['name'] = (element, event) => ...`.

## Static assets

```
static/
  css/app.css               the app's styles (the Kaldheim themes are for /theme-demo only)
  js/                        shared scripts, loaded by base.html
    csrf.js                  adds X-CSRFToken to same-origin write fetches (ticket 22)
    dom-utils.js             pure helpers: esc, mcManaPipsHtml, mcFormatMoney, mcPageData
    theme-init.js            resolves the "system" theme before first paint
    core.js                  data-action delegation, mcReady, Lucide icons, tile image picker,
                             quick find, card hover popup
    spa.js                   the SPA router and the leave-page guard
    spa-href.js, search-filters.js, advanced-search.js   shared widgets with pure helpers
    add-cards.js             the "Add cards" modal
    selection-mode.js        selection mode (partial _selection_mode.html)
    quantity-steppers.js     pool quantity steppers on tiles (binder page, My Collection);
                             loaded by the pages that use them
    pages/<page>.js          one module per page: sets, cards, card-detail, collection,
                             collection-owned, group-detail, search, settings, theme-demo
  build/                     the Svelte deck builder bundle (deck-builder.js, .css), built
                             from frontend/deck-builder/ by `npm run build` and committed
  vendor/                    Bootstrap 5.1.3, lucide 0.577.0, Barlow fonts (see security.md)
```

## JavaScript

### Load order

The scripts in `<head>` without `defer` (`csrf.js`, `dom-utils.js`, `theme-init.js`) run first: the theme must be set before first paint, and every later script may use `esc` and `fetch` with the CSRF token. The shared scripts have `defer` and run in order after the page is parsed. Page scripts sit inside the content block, also with `defer`, so they run after the shared ones and can use `mcActions`, `initTileImagePicker`, `bootstrap` and `lucide`.

### The SPA router and page scripts

`spa.js` catches same-origin link clicks, fetches the page, and swaps `#spaContent`. It first closes any open Bootstrap dialog; one that is still opening (Bootstrap ignores `hide()` during the fade-in) is closed once it is open, so no backdrop is left over the next page. Just before the swap it dispatches `mc:page-leave` on `document`, on every SPA navigation (back and forward included); code that must clean up when its page is left listens with `{ once: true }`. Scripts in the new content do not run when set through `innerHTML`, so `runScripts()` recreates every `<script>` element (with `async = false` to keep their order). A page script therefore runs again on every visit. Write it so it can:

- Wrap the module in an IIFE (`(function () { ... })();`): top-level `const` and `let` live in a scope shared by all classic scripts, so a second run would throw "Identifier has already been declared".
- Bind listeners to elements of the new content (they are new each time), or register `mcActions`, which are looked up at click time.
- Use `mcReady(fn)` when code must wait for the DOM on a full load.

### Escaping

Prefer `textContent` and `createElement`. Where a script builds HTML strings for `innerHTML`, every value that comes from the server or the user goes through `esc()`. The `innerHTML` uses that remain are listed in ticket 25. Each is a static string, an empty reset, or markup built with `esc()`.

### Type checks

Every script in `static/js/` (not `vendor/`) starts with `// @ts-check` and carries JSDoc types. `tsc --noEmit` checks them in strict mode (`strict: true`: null checks, no implicit `any`). Nothing is compiled or emitted: the files in `static/js/` are what the browser runs.

```bash
npm ci               # once: installs the pinned TypeScript (package-lock.json) into node_modules/
npm run typecheck    # tsconfig.json (page and shared scripts) + tsconfig.sw.json (service worker)
```

- Node 22 is pinned by `.nvmrc` and `engines` in `package.json`; CI reads `.nvmrc`. Node is a dev tool only: `uv sync` and `magic-collector serve` do not need it.
- `tsconfig.json` uses the DOM types; `tsconfig.sw.json` checks `sw.js` against the WebWorker types (it uses a `ServiceWorkerGlobalScope`-typed alias of `self`).
- `typings/globals.d.ts` describes what the scripts share through `window`: the helpers (`esc`, `mcPageData`, `mcActions`, `spaNavigate`, ...), the parts of Bootstrap and lucide that the scripts use, and the JSON answers of the app's routes (`McPickerResult`, `McNamesResponse`, ...). The answers mirror the Pydantic models in `schemas/responses.py`: change both together. The browser never loads this file.
- Type DOM lookups with a cast where the template always renders the element: `/** @type {HTMLInputElement} */ (document.getElementById('x'))`. Keep `| null` where the element is optional and the code checks it. A function declaration does not see a narrowing from outside it, so copy a checked value into a `const` first (`const form = formOrNull;`).
- No blanket `any`, no `@ts-ignore` or `@ts-nocheck`. Data from `JSON.parse`, `r.json()` and `mcPageData` is cast to the interface that describes it.
- A line that starts with a cast `(...)` continues the line before it unless that line ends with `;`, `{` or `}`. End the statement before it with `;`.
- `uv run pytest` runs the same check (`tests/test_js_typecheck.py`, skipped without `node` or without `npm ci`); CI runs `npm run typecheck`.

### Tests

Pure helpers are exposed on `window` in the browser and on `globalThis` in Node. Their tests are `tests/js/*.test.mjs` (Node's built-in runner, no npm dependencies), run by `tests/test_spa_js.py` from `uv run pytest`. Behaviour that needs a DOM (the SPA swap, the hover popup, the page scripts) is checked in a browser. Tests that check what a page script contains use `with_scripts(client, url)` from `conftest.py`, which returns the page HTML followed by the source of every local script it loads.

## Deck builder (Svelte)

The deck builder (`/deck/<id>` for a saved deck, `/deck/new` for an unsaved one) is a Svelte 5 component in TypeScript, mounted inside a normal Jinja page ([ADR 0009](../adr/0009-svelte-deck-builder.md)). It is the one part of the frontend with a build step and a framework; every other page is Jinja with the plain scripts above. It shows and edits the deck list (steppers, move, remove, the tabs, inline rename, Save on a new deck), adds cards from the quick search and the advanced search, and has the right column, grouping, export and the deck menu. It replaced `pages/deck-view.js` and `deck_view.html` in ticket 08; its behaviour is pinned by the checklist in `.scratch/interactive-deckbuilder/checklist.md`.

The build needs Node 22 (`.nvmrc`) and the pinned tooling: run `npm ci` once, then the commands below. Running the app needs neither (see Committed output).

```
frontend/deck-builder/
  vite.config.mts            the build: one IIFE script + one stylesheet into static/build/
  tsconfig.json              strict; svelte-check reads it (TypeScript 7 needs the content mapper)
  src/main.ts                mounts the two components, unmounts them on mc:page-leave
  src/DeckBuilder.svelte     the page component: state, changes, rename, save, leave guard
  src/AddPanel.svelte        the quick search: scope buttons, autocomplete, results
  src/SearchResult.svelte    one quick-search result
  src/AddButtons.svelte      + Main / + Side, shared by both result lists
  src/AdvancedResults.svelte the advanced search's results, in the modal under the shared form
  src/lib/builder-link.ts    BuilderLink: how the modal's results reach the builder
  src/ZoneList.svelte        the rows of one zone under the group titles, with the row buttons
  src/DeckTitle.svelte       the deck name with inline rename
  src/DeckOverview.svelte    the right column: preview, ownership, curve, checks, warnings
  src/EditDeckModal.svelte, PasteListModal.svelte, ConfirmModal.svelte   the deck menu's dialogs
  src/lib/modal.ts           refills a dialog when it opens, closes it, disposes its Bootstrap instance
  src/lib/export.ts          the export list's text and file name
  src/lib/api.ts             the JSON from the server (mirrors DeckBuilderView in schemas/responses.py)
  src/globals.d.ts           the shared window helpers it uses (mcPageData, spaNavigate, bootstrap.Modal)
  src/lib/changes.ts         the request each row button sends (the rule is the server's)
  src/lib/requests.ts        postJson, getJson and the message a failed answer shows
  src/lib/search.ts          the search URLs, the scopes, "Have N" / "Missing", the count line
  src/lib/*.ts               pure helpers, tested in tests/js/deck-builder/
```

```bash
npm run build          # build static/build/deck-builder.js and .css; commit them
npm run build:watch    # rebuild on every change while Flask serves the files
npm run typecheck      # also runs svelte-check over frontend/deck-builder
```

- **Data.** The page (`templates/deck_builder.html`, context from `services/deck_pages.builder_page` / `new_builder_page`) renders `#deckBuilderRoot`, the builder view in a `deck-builder-data` JSON block (model `DeckBuilderView`), the page's fixed options in `deck-builder-options` (`DeckBuilderOptions`: the Edit dialog's formats, the group modes, the `?group=` mode and the `?missing=` names), the stylesheet and the script. Every number and rule the component shows comes from the server: prices, line values, totals, the deck value, each row's ownership (`status`, from `domain/deck_rules.deck_ownership`), the groups (for every mode, so switching the mode needs no request), the curve, the checks, the warnings, the preview and the cover with its artist credit. Each row also carries its full card image (`image`, the front face of a double-faced card, never an art crop): the preview shows the hovered row's card and falls back to the deck's preview when no row is hovered or the row has no image. The deck's preview (`domain/deck_rules.deck_preview`) is the cover's card when the cover came from a card in the deck, else the card with the most copies, else the cover. The component only formats it (`lib/format.ts`). Change `api.ts` and the Pydantic models together.
- **Changes.** A row button sends one change (`lib/changes.ts`) and the component shows the view the server answers with; it never computes a quantity, total or price itself.
  - Saved deck: `POST /deck/<id>/cards` stores the change and answers with the new view; the inline rename goes to `POST /api/deck/<id>/rename` at once. A saved deck is therefore never unsaved and has no Save button (owner decision, ticket 05).
  - New deck: the component keeps the lines the server last returned. `POST /api/deck/draft_view` takes them with one change, applies the stored deck's rule (`domain/deck_rules.apply_card_change`) and answers with the new lines and their view; it stores nothing and looks names up in the local catalog only. **Save deck** posts the lines to `POST /api/deck/save_draft`, whose answer carries the stored deck's view; the URL becomes `/deck/<id>`. Until then `window.mcNavigationGuard` makes `spa.js` offer Save / Cancel / Drop on leaving.
  - Adding: **+ Main** / **+ Side** send a change with `add: true` (quantity 1), which adds one copy to the row (4 → 5) or starts it, on a saved and a new deck alike (owner decision, ticket 06). The server refuses an add with a quantity below 1 or with `move`, and a row never grows past 100,000 copies (`domain/deck_rules.MAX_ROW_QUANTITY`).
  - Deck actions update the page in place too (owner decision, ticket 07): **Edit deck** and **Paste list** post the form to `POST /update_deck` and **Empty deck** posts `POST /deck/<id>/clear`; both answers carry the view. Paste list replaces the cards and sends the header fields with it (the route stores them all); the server parses the text (`domain/decklist.parse_decklist_text`, which skips `//` lines and a trailing set code). On a new deck the same actions go to `draft_view` (`paste`, or the new name, format and description); a pasted list must keep to the deck limits (`MAX_DECK_ROWS`, `MAX_ROW_QUANTITY`), and the cover URL is kept until Save. The Edit dialog previews a format's warnings with `GET /api/deck/<id>/warnings?format=` (a new deck: `draft_view` with that format). **Add deck to collection** goes to the deck's binder, **Delete deck** to `/decks`; export builds the text in the browser (`lib/export.ts`).
  - Cover: **★** on a row of a saved deck posts `POST /deck/<id>/cover` with the card name. The server (`services/decks.set_cover_card`) checks that the deck holds the card and stores its best printing's art crop with the card id (the artist credit, C9), releases an upload it replaced, and answers with the view; `view.cover.card_name` marks the current cover's ★ as pressed. A new deck has no ★: it shows no cover until Save.
  - Commander (deck-builder-fixes 02): when `view.has_commander` (the format is in `domain/deck_rules.COMMANDER_FORMATS`), main-deck rows get a shield button. A saved deck posts `POST /deck/<id>/commander` (`{name, commander}`); a new deck sends the `commander` edit to `draft_view`, which also takes and answers the draft's `commanders` (sent with every draft request and with `save_draft`). The rule (main deck only, at most two) is `domain/deck_rules.marked_commanders`; the server's refusal shows as the notice. The rows carry `is_commander`, the view `commanders`, and the groups of every mode start with a "Commander" group. Export writes the marked cards under `// Commander`.
  - The dialogs are Bootstrap modals rendered by the components, opened by `data-bs-toggle` on the menu items. `lib/modal.ts` refills them on `show.bs.modal` and disposes the Bootstrap instance on unmount: after `hidden.bs.modal` while one is still displayed (`spa.js` hides it on leaving, and Bootstrap removes the backdrop and the scroll lock only at the end of the hide). A dialog's action shows its failure in the dialog too.
  - One request runs at a time (the buttons are disabled meanwhile). A failure shows the server's `message` inline, or "Change failed, try again." for a network error; no `alert()`, no reload. The CSRF token comes from `csrf.js`, which wraps `fetch`.
- **Search.** The quick search (`AddPanel.svelte`) asks `GET /api/card_search?q=&scope=` 180 ms after the last key, from 2 characters, and fills the `<datalist>` from `GET /api/card_names?q=`; a newer search aborts the older one. The advanced search keeps the shared server-rendered form (`_advanced_search_form.html`) in a Bootstrap modal on the page; `AdvancedResults.svelte` takes over its submit and `mc-search-reset` events, asks `GET /api/deck_advanced_search` and shows the results below the form. Card images are shown whole, never cropped (C8).
- **Mount.** The bundle is a classic script, so it runs on every visit like the other page scripts. Only the first run's Svelte runtime is used: it stores its script URL and `start()` as `window.mcDeckBuilder`, and later runs call that `start()`, because Svelte never removes the `reset` listener it puts on `document` and each extra runtime would add one (ADR 0009, section 5). When a later run's script URL differs (a new `?v=` after a deploy), the page loads once in full instead, so the new bundle never shares a page with the old runtime, stylesheet or view shape. `start()` reads the data with `mcPageData`, mounts `DeckBuilder` into the root and `AdvancedResults` into `#deckAdvancedResults`, and registers one `mc:page-leave` listener that unmounts both. They share one `BuilderLink`: the builder fills in `link.busy()` (a function over its own state, so there is one source of truth) and `link.add(name, isSideboard)`, which resolves to null or the failure message; the results show that message in the modal, and the builder shows it above the list. Listeners on `window` or `document` go through `<svelte:window>` / `<svelte:document>` or an `$effect` with a cleanup, so the unmount removes them. Requests still running are aborted on unmount (one `AbortController` per instance).
- **Layout.** On a window of at least 1024 × 600 pixels, `app.css` makes `.mc-main` as tall as the window when it holds the builder (`.mc-main:has(> .mc-deck-builder)`, so it also applies after a SPA navigation), and `.mc-db-body` takes the room under the header. The three columns (`.mc-db-add`, `.mc-db-list`, `.mc-db-preview`) each scroll on their own. `.mc-db-tabs` is sticky at the top of the list's scroll area, and at the top of the page on a smaller window, where the page scrolls as before and the columns stack as list, overview (`.mc-db-preview`), search. The preview follows the hovered row only while `(min-width: 1024px) and (hover: hover)` matches (Svelte's `MediaQuery` in `DeckBuilder.svelte`); otherwise it shows `view.preview`, the deck's main card.
- **Committed output.** `uv sync` and `magic-collector serve` need no Node: the bundle is in the repo and in the wheel. After changing `frontend/`, run `npm run build` and commit `static/build/` with the source. CI rebuilds it and fails when the result differs. `.gitattributes` marks the folder as generated.
- **No dev server.** Vite's dev server injects inline scripts and styles, which the CSP forbids. Use `build:watch`.
- **CSP rules for components.** Component `<style>` blocks go into `deck-builder.css` (`css: 'external'`). No `style=` attribute and no `{@html}` in a component (a test checks): use a class, or `style:property={value}` for a value computed at run time. Components import no assets (a test fails on a `data:` URL in the stylesheet). `svelte/transition` and `svelte/animate` are not used yet.
- **Checks.** `tests/web/test_deck_builder_view.py` checks the page, the view and the bundle, `tests/web/test_deck_builder.py` the routes the builder calls (`conftest.builder_view(client, id)` reads a page's view); the pure helpers have Node tests; the component is checked in a browser by the scripts in `.scratch/interactive-deckbuilder/browser-check/` (`check_<ticket>.py`, shared set-up in `harness.py`).

## Installable app (ticket 27)

- `static/site.webmanifest` describes the app (icons 192/512 and a maskable 512, `display: standalone`). `base.html` links it and sets the light and dark `theme-color`.
- The service worker is `static/js/sw.js`, served by `site.service_worker` at `/sw.js` (root scope, `Cache-Control: no-cache`, the app version in its cache name). `core.js` registers it. It answers `/static/` from its cache first. Static URLs therefore carry the file version: `url_for('static', ...)` adds `?v=<mtime>` (`web/static_versions.py`), so a changed CSS or JS file has a new URL and is fetched; the worker drops the older versions and, offline, serves any cached version. The SPA router never reloads `<head>`, so without the version a changed `app.css` would stay old until a full reload.
- It caches only `/static/` files and `/offline` (`templates/offline.html`, which does not extend `base.html` so it holds no personal data). Pages are fetched and never stored; API answers, uploads and every non-GET request go to the network. Do not widen this: cached HTML would keep one user's data on the device after logout.
- Phone rules are at the end of `app.css` (after the `data-cols` grid rules, so they win). Touch screens get 44 px controls and no hover popup. The fixed footer rests directly on the tab bar: both use `--mc-tabbar-h` (61 px plus the safe-area inset), so change that one variable when the tab bar's height changes.
- `tests/web/test_pwa.py` checks the manifest, the worker's rules and the offline page. Installing and offline behaviour are checked by hand in a browser.
