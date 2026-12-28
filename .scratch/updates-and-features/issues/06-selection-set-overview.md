# 06: Selection mode on set overview — all four actions

**What to build:** On a set overview the user can enable selection mode, pick multiple cards (including select-all), and act on the batch with four actions: **add to collection** (confirm step showing count and before/after quantities; increments existing quantities; non-foil qty 1 into My Collection), **add to binder** (picker of existing binders plus create-new with the selection as first members), **add to deck** (picker of existing decks plus create-new prefilled with the selection), and **export** (downloads a `.txt` file, one `<quantity> <card name>` line per card, Arena format). The selection widget is built as a reusable partial.

**Blocked by:** 04 (Single-pool migration & storage)

**Status:** done

- [x] Selection mode toggles on/off on the set overview; checkboxes appear on cards with select-all
- [x] The selection survives page interactions within the overview and clears when the mode is turned off
- [x] Add to collection: confirmation shows how many cards will be added and before/after quantities; owned cards increment by 1; result lands in My Collection as non-foil
- [x] Add to binder: picker of existing binders + "create new binder" (inline name); the new binder's first members are the selection
- [x] Add to deck: picker of existing decks + "create new deck" prefilled with the selection
- [x] Export: downloads `<set>-selection.txt` (or similar) with one `quantity card name` line per selected card
- [x] The widget is a reusable partial with a documented interface (how a page opts in and supplies callbacks/endpoints)
- [x] Each action has a test asserting the resulting database state from an external-observable perspective


## Comments

### 2026-12-28 — completed

- Reusable partial `templates/_selection_mode.html`: checkbox overlay, toggle button, select-all/action bar, confirmation and picker modals. Documented opt-in interface in the partial header: page sets `selection_scope`, `selection_set_code`, optional `selection_container` (default `#cardsGrid`), includes the partial, and items expose `data-card-id` + `data-card-name` (or `.mc-card-name`). Selection/mode persist per scope in `sessionStorage` and clear when toggled off.
- Set overview (`cards.html` / `_card_tile.html`) includes the partial and adds `data-card-name` to tiles. Selection survives sort/owned/filter SPA reloads via `sessionStorage`; DOM-bound toggle/persistence needs the user's one-time browser check (per repo JS seam rules).
- Shared endpoints: `GET /api/selection/options` (binders excluding My Collection + decks), `POST /api/selection/collection/preview` (count + before/after non-foil qty), `POST /api/selection/collection/add` (increments pool by 1 non-foil per card), `POST /api/selection/binder` (existing picker or inline `new_name`, membership only), `POST /api/selection/deck` (existing deck merge or new deck prefilled with selection), `POST /api/selection/export` (`<set>-selection.txt`, `1 <card name>` lines).
- Tests: `tests/test_selection_mode.py` (14 tests) cover rendered selection controls/config, preview before/after, add-to-collection pool state, unowned add, binder existing/new membership + unchanged pool, deck existing/new DB state, export filename/body, options, empty-selection rejection.
- `uv run pytest` → **80 passed**.
- Unblocks: 08 still needs 07.

### 2026-12-28 — review fixes

- Fixed selection partial initialization: script now boots on DOMContentLoaded / next tick so the widget works on direct page loads and reloads, not only SPA swaps. Select-all only picks visible (unfiltered) tiles.
- Enforced ADR 0001 in `/api/selection/binder`: only cards present in My Collection (either finish) become binder members; a selection with none owned returns 400 and creates no binder. Added tests.
- Deduplicated `card_ids` on receipt; unknown-only selections now return 400; export rejects invalid selections.
- Client export reads the filename from `Content-Disposition` instead of duplicating server naming.
- Added tests for unowned-skip, new-binder-with-only-unowned rejection, dedupe and unknown-id rejection.
- `uv run pytest` → **80 passed**.

### 2026-12-28 — refinement (UI placement & click-to-select)

- Moved the **Select cards** toggle into the toolbar row next to the filter box (inside a shared `.mc-toolbar-left` group; action bar expands beneath it).
- Replaced checkbox overlays with click-to-select: in selection mode all tiles are grayed out; clicking a tile (capture handler prevents navigation) toggles it, showing full color and a large centered check mark; clicking again deselects. Select-all still targets visible tiles. Needs the same one-time browser check for the DOM-bound visuals.
- `uv run pytest` → **80 passed**.
