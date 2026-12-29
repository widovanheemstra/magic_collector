# 25: Move inline JavaScript from templates into static modules

**What to build:** About 1,950 lines of inline `<script>` live in templates. Move them to `static/js/<page>.js` so they can be linted, tested and covered by a strict CSP.

**Blocked by:** 22

**Status:** done

**Requirements:** S10; Spec §Frontend

## Acceptance criteria

- [x] No inline `<script>` blocks and no inline event handlers (`onclick=` etc.) remain in templates; data the scripts need is passed via `data-*` attributes or a JSON `<script type="application/json">` block
- [x] One module per page plus shared helpers (`esc`, CSRF fetch, mana pips); pure helpers exposed for Node tests like the existing ones
- [x] Prefer `textContent`/DOM building over `innerHTML`; remaining `innerHTML` uses go through `esc()` and are listed in the ticket comments
- [x] Node tests for the extracted pure helpers (done); behaviour checked in the browser for each page (list them in the comments) (NOT done: see the comment)
- [x] `docs/dev/frontend.md` written
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Notes

May be split per page into several PRs; keep the ticket open until all pages are done.

## Comments

- 2026-12-29 (Claude Opus 5.5): done for every page in one change. There is no inline `<script>` code, `on*=` handler or `javascript:` URL left in any template, and `tests/web/test_no_inline_js.py` enforces it. Shared: `dom-utils.js` (pure: `esc`, `mcManaPipsHtml`, `mcFormatMoney`, `mcPageData`; Node tests in `tests/js/dom_utils.test.mjs`), `theme-init.js`, `core.js` (`data-action` / `data-input-action` / `data-change-action` delegation to `window.mcActions`, icons, tile picker, quick find, hover popup), `spa.js` (router and leave guard; recreated scripts get `async=false` so they keep their order), `add-cards.js`, `selection-mode.js`. One module per page in `static/js/pages/`: sets, cards, card-detail, collection, group-detail, deck-view, search, settings, theme-demo. Page data goes through `|tojson` JSON blocks; the currency symbol is on `<body data-currency-symbol>`. Shared scripts are now `defer` in `<head>` and page scripts `defer` in the content, so page scripts always run after the shared ones. The `<style>` blocks of `base.html` moved to `app.css`. The quick-find datalist now escapes names with `esc()` (it escaped only quotes). Nine tests that looked for script text in the page HTML now read the scripts through `conftest.with_scripts()`; none were removed.
- Remaining `innerHTML` uses, all static strings, empty resets or `esc()`-built markup: add-cards.js (list reset; static icon), advanced-search.js (tag reset), core.js (tile-picker static messages and reset; quick-find options via `esc`; hover popup skeleton, static), selection-mode.js (tbody and select resets), spa.js (the content swap of same-origin HTML; the leave-modal skeleton, static), pages/cards.js, collection.js, sets.js and settings.js (button labels: static or the button's own earlier markup), pages/deck-view.js (draft rows, results, advanced results and warnings, all through `esc()` and `mcManaPipsHtml`; static empty and failure messages).
- **Browser check: NOT done.** In this session the sandbox blocks local port binding, and headless Chromium fails on a macOS mach-port permission, so no page could be loaded in a browser. Before closing for real, check each page in a browser with the console open: home, sets (filter, scope, sync), set cards (filter, quick add, refresh, add set, selection mode), card detail (steppers, add copy, binder ticks), collection (filter, update prices, new binder with picker and upload), binder (filter, steppers, remove, edit, delete, make deck, add cards modal), decks, deck builder (new deck draft and save, add search, advanced search, paste list, rename, steppers, move, warnings, leave guard), search (filters, selection mode across pages), settings (theme, currency, data actions), quick find, hover popup, SPA navigation back and forth between these pages.

Browser check by the owner (2026-12-29): pass on every page in the list above, console clean in a window without extensions (the only error seen earlier, searchAnalyzer.js, came from a browser extension).
