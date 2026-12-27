# 09: Menu restructure with Deck Builder entry

**What to build:** The left menu is ordered Home → Sets → Collection → Decks → Deck Builder → Advanced search, with quick-find kept at the top directly below the title and the Add cards button and footer (currency, Settings) unchanged. The mobile tab bar follows the same section order. The new Deck Builder entry opens the create-new-deck flow directly. The active-section highlighting works after in-app navigation for the new order.

**Blocked by:** 01 (Test harness)

**Status:** ready-for-agent

- [ ] Desktop sidebar sections appear in the spec order; quick-find stays directly below the title; Add cards button and footer are unchanged
- [ ] Mobile tab bar follows the same section order
- [ ] Deck Builder menu item opens the create-new-deck flow
- [ ] Active-section highlighting (including after SPA navigation) matches the new order and prefixes
- [ ] A rendered-navigation test asserts the section order, so a future reorder fails loudly
