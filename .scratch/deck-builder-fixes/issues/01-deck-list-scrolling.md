# 01: Deck list scrolls inside the window; tabs and preview stay visible

**What to build:** On the deck builder (`/deck/<id>`, `/deck/new`), a long deck list scrolls inside its own column. The Main/Sideboard tab bar stays at the top of the list, and the preview column stays visible. Spec: `../spec.md` (D10).

- Desktop (`min-width: 1024px` **and** `min-height: 600px`):
  - `.mc-db-body` fills the rest of the window under the deck header (`.mc-db-head` and the notice), so the page itself does not scroll. Prefer a flex/grid chain with `min-height: 0` over a hard-coded header height. If that is not possible, compute it in CSS (`calc(100dvh - ...)`), not in JS.
  - The three columns scroll on their own (`overflow-y: auto`):
    - `.mc-db-add`: the add panel; its search results can be long.
    - `.mc-db-list`: the list. `.mc-db-tabs` (tabs and the group-by menu) stays fixed at the top. Only the tab panels scroll.
    - `.mc-db-preview`: it scrolls when taller than the window, with the card image at the top.
  - The group-by dropdown and the row action buttons must not be clipped by the new `overflow` (Bootstrap dropdowns use Popper; check that the menu still opens fully).
- Smaller windows (<1024 px wide or <600 px tall): keep the stacked layout and page scrolling, and make only `.mc-db-tabs` `position: sticky; top: 0` (with a background so rows don't show through).
- CSS only, in `static/css/app.css`, next to the existing `.mc-db-*` rules. No inline CSS (docs/dev/security.md). If Svelte markup must change (e.g. a wrapper around the panels), run `npm run build` and commit `static/build/`.
- Docs: a line in `docs/dev/frontend.md` (Deck builder) about the scroll areas, and a line in `docs/user/features.md` if it describes the deck page layout.

Check it in a browser: 1280×800 and 1920×1080 with a 60+ row deck, and a narrow window (<1024 px) plus a short one (<600 px tall). The existing `tests/web/test_deck_builder_view.py` and the JS tests keep passing.

**Blocked by:** None

**Status:** done

- [x] At ≥1024×600 the page does not scroll; the list scrolls with the tabs fixed on top
- [x] The preview column (image, ownership, checks, warnings) stays visible while the list scrolls, and scrolls on its own when taller than the window
- [x] The add panel's search results scroll on their own
- [x] The group-by menu and row actions are not clipped
- [x] Below 1024 px wide or 600 px tall: page scrolling, sticky tab bar
- [x] `npm run build` output committed if the Svelte source changed; `npm run typecheck` passes
- [x] Docs updated

## Comments

- 2027-01-01 (agent): CSS only (`static/css/app.css`, "A long deck fits the window"); no Svelte change. `.mc-main:has(> .mc-deck-builder)` becomes a window-tall flex column, `.mc-db-body` takes the rest (`grid-template-rows: minmax(0, 1fr)`), the three columns get `overflow-y: auto`, and `.mc-db-tabs` is `position: sticky; top: 0` everywhere (inside the list's scroll area on desktop, the page on small windows). Docs: `docs/dev/frontend.md` (Layout), `docs/user/features.md`.
- **Not checked in a browser**: the agent's sandbox could neither bind a port nor start Chromium. The unchecked boxes above need a look at 1280×800, 1920×1080, <1024 px wide and <600 px tall (see the pick-up notes in the final report / PR).
- 2027-01-01 (owner): every browser check done and works. Change from D10 (owner decision): on a small window the preview is no longer at the bottom. The stacked order is list, then the deck's main card and stats, then the search. The preview follows the hovered row only on a wide window with a mouse (`(min-width: 1024px) and (hover: hover)`); elsewhere it shows the deck's main card.
