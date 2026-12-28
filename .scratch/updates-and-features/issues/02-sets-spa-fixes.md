# 02: Sets page & SPA navigation fixes

**What to build:** Clicking the All/Owned toggle on a set page reloads that same set page with updated parameters instead of dumping the user on Home. Search pagination keeps the user on the search page with filters intact. The large hover preview of a card disappears as soon as the user clicks through to the card detail page. Clickable set rows and card tiles show a pointer cursor on hover.

**Blocked by:** 01 (Test harness)

**Status:** done

- [x] The All/Owned toggle on a set page lands on that set page with `owned` applied, not on Home
- [x] Search pagination links preserve the current page path and all filter parameters
- [x] Any other query-parameter-only link in the app resolves against the current page (regression test covers the class of bug, not just the one instance)
- [x] The hover preview is dismissed when a card link is clicked, and does not reappear over the card detail page
- [x] Set rows and card tiles show a pointer cursor on hover

## Comments

### 2026-12-28 — completed

- Commits: `4a319b6` (fixes + tests), `215f731` (review fixes: stronger assertions, CSS fixture, router wiring test).
- `uv run pytest` → **18 passed**; real `magic_collector.db` untouched.
- Fix: query-only hrefs now resolve against `location.origin + location.pathname` via the extracted pure helper `static/js/spa-href.js` (`spaResolveHref`, loaded by `base.html`); the click router calls it instead of `new URL(href, window.location.origin)`.
- Hover preview: a document-level `click` listener in the popup IIFE hides the popup when a `[data-preview-src]` card link is clicked, so it does not linger after SPA navigation. Per agreed decision this is DOM-bound and **needs the user's one-time browser check** (no faked DOM test).
- Cursors: `.set-tile { cursor: pointer; }` and `cursor: pointer` on the first `.mc-card-tile` rule in `static/css/app.css`.
- Tests: Node built-in `node --test` regression suite for the href resolver (`tests/js/spa_href.test.mjs`, run through `tests/test_spa_js.py`, skipped when `node` is absent), toggle hrefs + owned filter (`tests/test_sets.py`), pagination filter preservation (`tests/test_search.py`), served CSS cursor rules + router wiring (`tests/test_static_assets.py`).
- Pre-existing issues observed during review, fixed separately in ticket 11 (`9e64fb6`):
  - `search_cards()` uppercased the `set` filter but cards/sets store lowercase codes, so `/search?set=tst` returned 0 results.
  - The SQLite price range filters compared JSON string prices against numeric bounds, so `price_max` returned 0 results and `price_min` never excluded anything.
- Unblocks: 03, 04, 07, 09 (remaining tickets stay blocked by their predecessors: 05/06 by 04, 08 by 06+07, 10 by 09).
