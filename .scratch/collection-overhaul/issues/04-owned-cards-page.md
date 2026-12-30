# 04: Reusable grid and pagination, and `/collection/owned`

**What to build:** Extract `_card_grid.html` (macro wrapping `_card_tile.html`) and `_pagination.html` (out of `search.html`); `/search` uses both. Add `/collection/owned`: the advanced search form (action `/collection/owned`, owned checkbox hidden) above the grid of pool cards, 60 per page, name order, with selection mode. Owned is forced server-side. `/collection/<My Collection id>` and `/collection?view=cards` redirect here. The Cards stat box links here.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] `_card_grid.html` and `_pagination.html` macros; `/search` uses them and its tests pass
- [ ] `/collection/owned` shows only pool cards, whatever the `owned` parameter says
- [ ] Search parameters (set, rarity, type, colors/color_mode, …) filter the grid and survive pagination
- [ ] Owned checkbox hidden on this page
- [ ] Selection mode works on the grid
- [ ] Both Cards stat boxes (Home and Collection) link to `/collection/owned`
- [ ] Old My Collection URL and `view=cards` redirect here
- [ ] Route is private; ownership test with another user's pool
- [ ] Docs updated (`docs/dev/frontend.md` for the macros, user guide)

## Comments
