# Frontend

Templates, CSS, JavaScript and the SPA router. There is no build step and no JS framework. The scripts are type-checked by `tsc`, but the browser gets the same files (see [Type checks](#type-checks)).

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
  <script type="application/json" id="deck-data">{{ {"id": deck.id, "name": deck.name}|tojson }}</script>
  <script defer src="{{ url_for('static', filename='js/pages/deck-view.js') }}"></script>
  ```

  The script reads it with `window.mcPageData('deck-data')`. Small values can also be `data-*` attributes. The display currency symbol is on `<body data-currency-symbol>` (`window.mcCurrencySymbol()`).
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
                             collection-owned, group-detail, deck-view, search, settings,
                             theme-demo
  vendor/                    Bootstrap 5.1.3, lucide 0.577.0, Barlow fonts (see security.md)
```

## JavaScript

### Load order

The scripts in `<head>` without `defer` (`csrf.js`, `dom-utils.js`, `theme-init.js`) run first: the theme must be set before first paint, and every later script may use `esc` and `fetch` with the CSRF token. The shared scripts have `defer` and run in order after the page is parsed. Page scripts sit inside the content block, also with `defer`, so they run after the shared ones and can use `mcActions`, `initTileImagePicker`, `bootstrap` and `lucide`.

### The SPA router and page scripts

`spa.js` catches same-origin link clicks, fetches the page, and swaps `#spaContent`. Scripts in the new content do not run when set through `innerHTML`, so `runScripts()` recreates every `<script>` element (with `async = false` to keep their order). A page script therefore runs again on every visit. Write it so it can:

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
- `typings/globals.d.ts` describes what the scripts share through `window`: the helpers (`esc`, `mcPageData`, `mcActions`, `spaNavigate`, ...), the parts of Bootstrap and lucide that the scripts use, the page-data blocks (`McDeckData`, ...) and the JSON answers of the app's routes (`McPickerResult`, `McDeckCardSavedResponse`, ...). The answers mirror the Pydantic models in `schemas/responses.py`: change both together. The browser never loads this file.
- Type DOM lookups with a cast where the template always renders the element: `/** @type {HTMLInputElement} */ (document.getElementById('x'))`. Keep `| null` where the element is optional and the code checks it. A function declaration does not see a narrowing from outside it, so copy a checked value into a `const` first (`const form = formOrNull;`).
- No blanket `any`, no `@ts-ignore` or `@ts-nocheck`. Data from `JSON.parse`, `r.json()` and `mcPageData` is cast to the interface that describes it.
- A line that starts with a cast `(...)` continues the line before it unless that line ends with `;`, `{` or `}`. End the statement before it with `;`.
- `uv run pytest` runs the same check (`tests/test_js_typecheck.py`, skipped without `node` or without `npm ci`); CI runs `npm run typecheck`.

### Tests

Pure helpers are exposed on `window` in the browser and on `globalThis` in Node. Their tests are `tests/js/*.test.mjs` (Node's built-in runner, no npm dependencies), run by `tests/test_spa_js.py` from `uv run pytest`. Behaviour that needs a DOM (the SPA swap, the hover popup, the page scripts) is checked in a browser. Tests that check what a page script contains use `with_scripts(client, url)` from `conftest.py`, which returns the page HTML followed by the source of every local script it loads.

## Installable app (ticket 27)

- `static/site.webmanifest` describes the app (icons 192/512 and a maskable 512, `display: standalone`). `base.html` links it and sets the light and dark `theme-color`.
- The service worker is `static/js/sw.js`, served by `site.service_worker` at `/sw.js` (root scope, `Cache-Control: no-cache`, the app version in its cache name). `core.js` registers it. It answers `/static/` from its cache first. Static URLs therefore carry the file version: `url_for('static', ...)` adds `?v=<mtime>` (`web/static_versions.py`), so a changed CSS or JS file has a new URL and is fetched; the worker drops the older versions and, offline, serves any cached version. The SPA router never reloads `<head>`, so without the version a changed `app.css` would stay old until a full reload.
- It caches only `/static/` files and `/offline` (`templates/offline.html`, which does not extend `base.html` so it holds no personal data). Pages are fetched and never stored; API answers, uploads and every non-GET request go to the network. Do not widen this: cached HTML would keep one user's data on the device after logout.
- Phone rules are at the end of `app.css` (after the `data-cols` grid rules, so they win). Touch screens get 44 px controls and no hover popup. The fixed footer rests directly on the tab bar: both use `--mc-tabbar-h` (61 px plus the safe-area inset), so change that one variable when the tab bar's height changes.
- `tests/web/test_pwa.py` checks the manifest, the worker's rules and the offline page. Installing and offline behaviour are checked by hand in a browser.
