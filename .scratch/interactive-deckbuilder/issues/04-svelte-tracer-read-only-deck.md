# 04: Svelte tracer bullet: the read-only deck list

**What to build:** The first working path through the stack chosen in the ADR. On the new builder page (the route from the ADR), a Svelte component shows a deck's main deck and sideboard, with quantities, totals and prices, from a JSON endpoint. It works for a saved deck and for an unsaved new deck. Nothing can be edited yet. The old builder stays as it is.

- The build works as the ADR says: `uv sync` plus `magic-collector serve` still works, CI builds or checks the bundle, and the type check covers the Svelte/TS code.
- The component mounts on a full page load and on SPA navigation. It unmounts cleanly when you navigate away (check by navigating back and forth).
- The data reaches the page through a `|tojson` block or a private, owner-scoped JSON endpoint. Prices come from the server's pricing rules, with no price logic in the client.
- The CSP is not weakened. No inline JS or CSS, no CDN. Full card images are never cropped or altered, and art crops show the artist credit.

Spec: `../spec.md` (Part 2). Decisions: the ADR from ticket 03.

**Blocked by:** 01 (Type-check every app script with tsc), 02 (Deck builder behaviour checklist), 03 (ADR: Svelte deck builder)

**Status:** done

- [x] The new route shows the main and sideboard lists with totals and prices for a saved deck and for a new deck
- [x] The route is private, and another user's deck id answers like a missing deck (web tests, including the auth and ownership tests)
- [x] It mounts and unmounts correctly with SPA navigation (checked in a browser)
- [x] The inline-JS test, the CSP and the static-image test still pass; `uv run pytest --cov`, ruff, mypy and the type check pass
- [x] `docs/dev/frontend.md` describes the build and the mount

## Comments

### 2026-12-31: implemented, browser check pending

- Routes `/deck/<id>/builder` and `/deck/new/builder` (`decks.deck_builder`, `decks.deck_builder_new`), view `services/deck_pages.builder_view` / `new_builder_view`, model `DeckBuilderView`. Tests: `tests/web/test_new_deck_builder.py`, the ownership list, `tests/js/deck-builder/format.test.ts`, `svelte-check` in `tests/test_js_typecheck.py`.
- Build: Vite 8 IIFE into `static/build/` (committed, reproducible: two builds give the same bytes, no local paths in the bundle). CI rebuilds and fails on any change. Node pinned to 22.19.0 (`.nvmrc`), `engines` `>=22.18 <23`.
- `svelte-check` works with TypeScript 7.1.2 through `@sveltejs/ts-content-mapper` (official, MIT); no second TypeScript needed (ADR 0009 note added).
- `spa.js` dispatches `mc:page-leave` before every swap; `main.ts` unmounts on it.
- **Not verified in a browser.** The agent sandbox refuses port binding and Chromium's Mach ports. `browser-check/check_04.py` does the check without a port (the Flask app answers in-process): it checks the rows, prices, tabs, mana symbols, the new deck, five SPA round trips (one instance mounted, `document` listener count stable, no `mc:page-leave` listener left after leaving) and the console for CSP violations. The mount/unmount box stays open until it passes.

### 2026-12-31: browser check passed

The owner ran `browser-check/check_04.py` outside the sandbox: `PROBLEMS: none`. Rows, prices, tabs, mana symbols and the meta line are right. On five SPA round trips and on history back/forward, each swap was an SPA navigation, the old root was emptied by unmount, and the `document` listener count stayed at 28. The new deck page and the console (no CSP violations, no errors) are clean too. The first run found the meta line spacing bug (fixed in e4e2e05). Still to see: the first CI run on Linux (lockfile, build reproducibility).
