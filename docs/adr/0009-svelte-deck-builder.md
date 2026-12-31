# A Svelte deck builder inside the Jinja page, and the Node dev tooling

Status: **accepted**. Approved by the owner on 2026-12-31 (ticket 03), before any Svelte code was written.

The deck builder needs much richer interaction than the rest of the app: drag and drop, live statistics and undo are planned. `pages/deck-view.js` already keeps its own row state, re-renders by hand and reloads the page after some changes (checklist items 2.10 and 2.11). We decided to **rebuild only the deck builder as a Svelte component, written in TypeScript and mounted inside the existing Jinja page**. The rest of the app stays server-rendered Jinja with plain, type-checked JavaScript, and the backend stays Flask. The **built bundle is committed**, so the server never needs Node. This ADR also records the **Node and TypeScript dev tooling** that ticket 01 added. Spec: [interactive deckbuilder](../../.scratch/interactive-deckbuilder/spec.md), Part 2. Acceptance list: [behaviour checklist](../../.scratch/interactive-deckbuilder/checklist.md).

## Decision

### 1. Node and TypeScript dev tooling (ticket 01)

- `package.json` is `private` and lists dev tools only (`devDependencies`, exact versions). `package-lock.json` pins the whole tree. Install with `npm ci`.
- Node 22 is pinned by `.nvmrc` and `engines`. CI reads `.nvmrc`. Ticket 04 narrows both: `.nvmrc` names an exact 22.x release (22.18 or later) and `engines` becomes `>=22.18 <23`, so the committed bundle (section 3) and the type-stripped tests (section 8) see the same Node everywhere.
- TypeScript checks `static/js/` with `// @ts-check` and JSDoc in strict mode (`tsc --noEmit`, `tsconfig.json` for DOM scripts and `tsconfig.sw.json` for the service worker). The browser gets the same files. Shared globals and JSON answers are typed in `typings/globals.d.ts`.
- `uv run pytest` runs the check (`tests/test_js_typecheck.py`) and skips it without Node. CI runs `npm run typecheck`. Dependabot watches npm.
- Node is a **dev tool only**. `uv sync`, `magic-collector serve` and the wheel never need it. This stays true with Svelte (section 3). The Svelte runtime is the one npm package whose code reaches the browser, compiled into the bundle.

### 2. Svelte, in TypeScript, inside the Jinja page

- **Svelte 5** components, with `<script lang="ts">`, plus plain `.ts` modules for pure helpers. The exact versions are pinned in `package-lock.json` (ticket 04).
- No SvelteKit, no Svelte router and no Node server. Flask renders the page from `base.html` (sidebar, footer with the Fan Content disclaimer, tab bar) and the component fills one element in `#spaContent`.
- Sources live outside the Python package, in `frontend/deck-builder/` (`src/main.ts`, `src/*.svelte`, `src/lib/*.ts`), so the wheel ships only the build output.
- No `{@html}` in components. It is the Svelte form of `|safe`, and Svelte escapes everything else. Mana symbols and other markup are built from elements.

### 3. Build: Vite, with the output committed

- **Vite** with `@sveltejs/vite-plugin-svelte` builds one entry (`build.rollupOptions.input`, output format `iife`) as a **classic IIFE script** (not an ES module, see section 5). Library mode is not used, because it inlines every imported asset as a `data:` URL. It writes two files with fixed names: `src/magic_collector/static/build/deck-builder.js` and `deck-builder.css`. There is no content hash in the name, because `url_for('static', ...)` already adds `?v=<mtime>` (`web/static_versions.py`).
- `npm run build` builds and `npm run build:watch` (`vite build --watch`) rebuilds during development while Flask serves the files. The **Vite dev server is not used**: it injects inline scripts and styles and needs a websocket, so it would need a weaker CSP and a Node server.
- **The output is committed.** A clone with `uv sync` and `magic-collector serve` works without Node, and the wheel built by `uv_build` contains the files because they are under the package.
- **CI checks the committed bundle:** `npm ci`, `npm run build`, then checks that `git status --porcelain -- src/magic_collector/static/build/` is empty (unlike `git diff`, this also catches a new untracked file). A stale or hand-edited bundle fails. The build is deterministic for one lockfile and one exact Node version (section 1). Vite's bundler has platform-specific native packages, so `package-lock.json` must list the optional packages of every platform (macOS for contributors, Linux for CI). Ticket 04 checks this on the first CI run.
- Sourcemaps are not committed. Components import no assets: fonts, icons and images come from `static/vendor/`, `app.css` and Scryfall as today. A test fails on a `data:` URL in `deck-builder.css`, because `font-src` does not allow one.
- `.gitattributes` marks `static/build/` as `linguist-generated` so diffs fold in review. A pytest test checks that both files exist, so a Node-less install cannot lose them silently.
- **Service worker:** the bundle is a normal `/static/` file. The worker answers it from its cache by version, like every other script, and `sw.js` needs no change. It is not added to the precached shell.

### 4. JSON endpoints

The layers stay **blueprint → service → repository**, and every rule stays on the server. The builder does not compute ownership, prices, grouping, the mana curve or warnings. It shows the **builder view** that the server sends: the deck header, rows by zone with ownership and price, the totals and value, the groups for the chosen mode, the curve, the ownership summary and the warnings. `services/deck_pages.py` builds it. A Pydantic response model in `schemas/responses.py` describes it, and `frontend/deck-builder/src/lib/api.ts` mirrors that model by hand, as `typings/globals.d.ts` does for `static/js/` (change both together).

| Route | Status | Use |
|---|---|---|
| `GET /deck/<id>/builder`, `GET /deck/new/builder` | **new** page routes (section 6) | Jinja page with the first builder view in a `|tojson` block (`deck-builder-data`), so the first paint needs no fetch. _Ticket 07:_ a second block, `deck-builder-options`, holds what does not change during a visit (formats, group modes, `?group=`, `?missing=`); the view holds the groups of every mode, so switching the mode needs no request |
| `POST /deck/<id>/cards` | reused, answer **extended** | set, remove and move rows. The answer also carries the new builder view (added fields, the old builder ignores them), so the component can show the result without a reload. _Ticket 06:_ a change may carry `add: true` (added field), which adds the copies to the row instead of setting it (**+ Main** / **+ Side**, owner decision on checklist 3.4); the row stays at most 100,000 |
| `POST /api/deck/draft_view` | **new** | the builder view for the rows of an unsaved new deck, which is stored nowhere. A read with a body, so it is a POST with CSRF. It looks names up in the catalog only, never calls Scryfall, caps the number of lines and has `@limits.public_api`, like the other deck read APIs. _Ticket 05:_ it also takes one row change and applies the stored deck's rule to the lines on the server (`domain/deck_rules.apply_card_change`), so no deck rule exists only in the client. _Ticket 06:_ the change may carry `add: true` too. _Ticket 07:_ or a pasted list (`paste`, which replaces the lines, parsed by the server), and the description |
| `GET /api/deck/<id>/warnings?format=` | reused | format preview in the Edit dialog |
| `GET /api/card_search`, `GET /api/deck_advanced_search` | reused | the add-cards search and the advanced search |
| `POST /api/deck/save_draft`, `POST /api/deck/<id>/rename` | reused | Save, and the inline rename (stored at once, owner decision in ticket 05). _Ticket 05:_ the `save_draft` answer also carries the stored deck's builder view (added field) |
| `POST /update_deck` | reused | Edit dialog and Paste list (form data through `fetch`, uploads through `storage/uploads.py`). It already answers JSON (`DeckSavedResponse`). _Ticket 07:_ the answer also carries the saved deck's builder view (added field), so the page updates in place (owner decision) |
| `POST /deck/<id>/add_to_collection`, `POST /deck/<id>/clear`, `POST /delete_deck` | reused | deck menu. _Ticket 07:_ the `clear` answer also carries the builder view (added field) |

`GET /api/card_names` (autocomplete, checklist 3.6) is reused as it is. _Ticket 06:_ the owner had the autocomplete repaired, so the builder now asks it with the typed text (`?q=`), from 2 characters.

The page routes, `draft_view` and every deck route are private (login guard, not in `PUBLIC_ENDPOINTS`) and owner-scoped: another user's deck id answers like a missing deck. `GET /api/card_search` stays what it is today: public and rate-limited (`@limits.public_api`), as the search pages are (C11). Every write and `draft_view` need the CSRF token. Each body is parsed into a Pydantic schema. Errors never carry exception text. No route becomes an open card-data API (C13): the deck routes answer only about the user's own deck or draft, and the JSON read routes, `draft_view` included, are rate-limited.

### 5. Mount and unmount with the SPA router

- The page renders `<div id="deckBuilderRoot">`, the `deck-builder-data` JSON block, `<link rel="stylesheet">` to `build/deck-builder.css` (`spa.js` hoists page stylesheets into `<head>` and removes them on the next navigation) and `<script defer>` to `build/deck-builder.js`.
- The bundle is a **classic IIFE**, so it runs on every visit like the other page scripts: `runScripts()` recreates it after each swap. An ES module would run only once per document, because the browser keeps modules by URL, so a second visit would not mount.
- On each run, `main.ts` finds the root (or stops), reads the data with `mcPageData`, calls Svelte's `mount()`, and registers one teardown that calls `unmount()`.
- *Amended at cut-over (ticket 08):* each run brings its own copy of the Svelte runtime, and Svelte never removes the capture `reset` listener it puts on `document` for form bindings, so every visit left one more listener, holding on to the old runtime. The first run therefore stores its script URL and `start()` as `window.mcDeckBuilder`, and later runs call that `start()`, so every mount uses the first runtime. A later run whose script URL differs (a new `?v=<mtime>` after a deploy) loads the page in full instead: the old runtime must not mount against the new stylesheet (Svelte's scoped class names change) or the new view.
- **`spa.js` gets one addition:** in `navigate()`, just before it replaces `#spaContent`, it dispatches a `mc:page-leave` event on `document`. Every SPA navigation passes there: link clicks after the leave-page guard, and back/forward (`popstate`), which today skips the guard. The builder listens with `{ once: true }`. A full reload or a closed tab needs no teardown.
- Inside components, listeners on `window` or `document` use `<svelte:window>` / `<svelte:document>` or an `$effect` that returns a cleanup. Timers (the 180 ms search debounce) are cleared in that cleanup. Fetches still running are aborted with one `AbortController` on unmount. Bootstrap modal instances that a component opens are disposed on unmount. The builder sets `window.mcNavigationGuard` while it has unsaved work and clears it on unmount.
- Ticket 04 checks this in a browser: navigate between the builder and another page several times. One instance is mounted, the listener count does not grow, and no request finishes after leaving.

### 6. A separate route until cut-over (done in ticket 08)

- The new builder runs on `GET /deck/<id>/builder` and `GET /deck/new/builder` (endpoints in the `decks` blueprint, private and owner-scoped like `/deck/<id>`). The old builder on `/deck/<id>` and `/deck/new` stays as it is.
- No navigation links to the new route. The owner reaches it by URL.
- At cut-over (ticket 08), after the checklist passes in a browser, `/deck/<id>` and `/deck/new` render the new builder. Then `pages/deck-view.js`, the old template parts and the `/builder` routes are removed.

### 7. The CSP stays as strict as it is

The policy in `docs/dev/security.md` does not change: no `unsafe-inline`, no `unsafe-eval`, no CDN, `data:` stays out of `script-src` and `style-src`.

- Svelte compiles to plain JavaScript. It needs no `eval` or `new Function`, and the bundle is a `'self'` file.
- **Component styles** are compiled with `css: 'external'`, and Vite writes them into `deck-builder.css`. `css: 'injected'` is never used, because it adds `<style>` elements.
- **No `style` attribute** in component markup. A static `style="..."` is part of the template HTML that Svelte parses, so the CSP blocks it. A bound `style={...}` is banned as well: how Svelte applies it is a compiler detail that can change between versions, and one simple rule is easier to check. A value computed at run time uses a class or a `style:property={value}` directive, which sets the style through CSSOM, as `core.js` does for `data-bg`. A test scans `frontend/` for `style=` attributes and `{@html}`, like `test_no_inline_js.py` does for templates.
- `svelte/transition` and `svelte/animate` are not used in the rebuild. A later ticket that wants them first checks that they add no inline styles.
- Ticket 04 checks in a browser, with the enforced policy, that the console shows no CSP violation.

### 8. Tests

- **Server:** the builder view, `draft_view` and the extended `POST /deck/<id>/cards` answer are tested at the usual seam: the Flask test client in `tests/web/`, with the auth, ownership and CSRF tests (`test_accounts.py`, `test_ownership.py`, `test_every_builder_write_needs_the_csrf_token`). A test checks that the `deck-builder-data` block validates against the response model.
- **Pure TS helpers** (`frontend/deck-builder/src/lib/*.ts`: building an export list, parsing a pasted list for a draft, debounce, and so on) are tested by `tests/js/deck-builder/*.test.ts` on Node's built-in runner, next to the existing `tests/js/*.test.mjs`. Node 22.18 and later strips types without a flag (section 1), so the tests need no extra dependency. The helpers use only erasable syntax (`erasableSyntaxOnly`: no `enum`, no `namespace`), and imports name the `.ts` file (`allowImportingTsExtensions`). `tests/test_spa_js.py` runs them with the others and skips without Node.
- **Type check:** `svelte-check` checks the `.svelte` and `.ts` files in strict mode and is part of `npm run typecheck`. It uses the TypeScript language-service API through its `typescript` peer dependency, and the pinned TypeScript 7.x (the native port) may not offer that API. Ticket 04 tries it first. If it fails, `typescript` becomes the latest version that `svelte-check` supports, and TypeScript 7 stays for `static/js/` under an npm alias (`"typescript-native": "npm:typescript@7.x"`), which `npm run typecheck` calls for the two existing configs. _Outcome (ticket 04): `svelte-check` 4.8 supports TypeScript 7 through the official `@sveltejs/ts-content-mapper` package (`contentMappers` in `frontend/deck-builder/tsconfig.json`), so one TypeScript version serves both checks and no alias is needed._
- **Components** are checked in a browser against the behaviour checklist. Each ticket's report says what was not checked.

## Considered Options

**Front-end approach**
- **Keep plain JavaScript with JSDoc types.** Rejected: the builder already keeps its own state and re-renders by hand, and the planned features (drag and drop, undo, live statistics) would make that worse.
- **htmx or Alpine.js.** Rejected: htmx swaps server HTML, so undo and drag and drop are hard to do well. Alpine evaluates expressions from attributes and needs `unsafe-eval` (or its CSP build, which removes most of its features).
- **React or Vue.** Rejected: a larger runtime per visit and more code for the same component. Svelte compiles away most of its runtime, and its scoped styles fit an external stylesheet.
- **SvelteKit, or Svelte for the whole app.** Rejected: it brings its own router and server, conflicts with the Jinja pages and the SPA router, and would put a Node server in production. Outside the spec.
- **Svelte in plain JavaScript.** Rejected: the spec asks for TypeScript, and the JSON contract with Pydantic is checked best with real types.

**Build tool**
- **esbuild with a community Svelte plugin.** Rejected: the official Svelte tooling targets Vite.
- **Rollup alone.** Possible, but it needs more configuration for the same result. Vite wraps a Rollup-compatible bundler and has official Svelte support.
- **Svelte's compiler without a bundler.** Rejected: it gives one file per component plus the runtime imports, so the app would need an import map or many requests, and a module-based mount (see below).

**Where the bundle is built**
- **Built in CI only and attached to releases.** Rejected: a clone with `uv sync` would have no builder until someone runs Node, and the app is run from a clone.
- **Built at install time (a build hook in `uv_build`).** Rejected: every install, the server included, would need Node.
- **Committed (chosen).** Cost: generated code in the repo and a rebuild before each commit that changes `frontend/`. The CI diff check catches a missed rebuild.

**Mount**
- **ES module bundle.** Rejected: a module runs once per URL, so after an SPA navigation back to the builder nothing would mount without an extra classic loader script.
- **Load the bundle once from `base.html`.** Rejected: every page would download the builder.
- **Poll or use a `MutationObserver` on `#spaContent` to detect leaving.** Rejected: an explicit event from `spa.js` is simpler and runs at the right moment.

**Endpoints**
- **Compute the view in the client** (grouping, curve, ownership, price fallback). Rejected: those are domain rules (`domain/`, `services/pricing.py`). Copying them to TypeScript would split the rules and break "no business rules only in the client".
- **One generic JSON API for decks** (`GET/PUT /api/decks/<id>`). Rejected for now: the existing routes already cover every write, and a new API surface needs its own auth, ownership and CSRF tests. Only `draft_view` is new, because no route renders a deck that is not stored.
- **Store a new deck at the first change instead of `draft_view`.** Rejected: it changes behaviour 1.4 (`/deck/new` stores nothing) and fills the deck list with abandoned drafts.

**Route until cut-over**
- **Replace `/deck/<id>` at once, or switch it with a setting.** Rejected: the checklist must pass in a browser first. A setting would be one more option to document and remove later.

**Tests**
- **Component tests in jsdom with Testing Library or Vitest.** Rejected: more dependencies, and the DOM behaviour they cover needs a real browser for the SPA router and CSP anyway.
- **Generate TypeScript types from the Pydantic models.** Rejected for now: one more tool for a few models. The hand mirror plus the validation test is enough.

**Tooling (ticket 01)**
- **No type checking of `static/js/`.** Rejected: the spec asks for it, and it found real bugs.
- **Convert `static/js/` to TypeScript with a build.** Rejected: every script would need a build step. JSDoc keeps the files that the browser runs as they are.
- **Deno or Bun as the tool runtime.** Rejected: less common, and the Svelte tooling targets Node.

## Consequences

- These docs change with the code:
  - `docs/dev/frontend.md` (ticket 04): "no build step, no JS framework" becomes "except the deck builder", with its build, mount and CSP rules and the `npm run build` / `build:watch` commands.
  - `docs/dev/dependencies.md` (ticket 04): front-end libraries are vendored under `static/vendor/`, **except the Svelte runtime**, which is compiled into the bundle and pinned by `package-lock.json`. "Node is a dev tool only" stays true for the server. The `package.json` description ("nothing is built") changes too.
  - `docs/dev/security.md` (ticket 04), Third-party assets: the bundle is not byte-identical to an upstream release and is not loaded with SRI. It is a `'self'` file built from pinned sources, and the CI diff check guards it.
  - `docs/dev/testing.md` (ticket 04): the TS helper tests in `tests/js/deck-builder/`.
  - AGENTS.md (ticket 08, at cut-over): the frontend paragraph, the build commands and the JS test line.
- A contributor who changes `frontend/` needs Node 22 and runs `npm run build` before committing. A contributor who changes only Python or `static/js/` does not.
- The JSON contract of the builder view has two descriptions (Pydantic and TypeScript). The validation test keeps the server side honest. The TypeScript side is kept in step by review.
- `spa.js` gains the `mc:page-leave` event.
- The security rules (login guard, owner scoping, CSRF, POST-only writes, no inline JS or CSS) and C1–C14 apply unchanged ([ADR 0002](0002-app-factory-and-layered-package.md), [ADR 0005](0005-deployments-and-security-model.md), [ADR 0007](0007-multi-user-ownership.md), [ADR 0008](0008-scryfall-and-fan-content-compliance.md)). Full card images stay unaltered, and art crops keep their artist credit.
- The checklist's open bugs (2.10, 2.11, 3.4, 3.6, 4.5, 6.4) are not decided here. The tickets that rebuild each part ask the owner. The extended `POST /deck/<id>/cards` answer makes it possible to fix 2.10 (reload after a change) and 2.11 (stale header), but whether the rebuild fixes them is the owner's choice in ticket 05.
