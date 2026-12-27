# 02: Sets page & SPA navigation fixes

**What to build:** Clicking the All/Owned toggle on a set page reloads that same set page with updated parameters instead of dumping the user on Home. Search pagination keeps the user on the search page with filters intact. The large hover preview of a card disappears as soon as the user clicks through to the card detail page. Clickable set rows and card tiles show a pointer cursor on hover.

**Blocked by:** 01 (Test harness)

**Status:** ready-for-agent

- [ ] The All/Owned toggle on a set page lands on that set page with `owned` applied, not on Home
- [ ] Search pagination links preserve the current page path and all filter parameters
- [ ] Any other query-parameter-only link in the app resolves against the current page (regression test covers the class of bug, not just the one instance)
- [ ] The hover preview is dismissed when a card link is clicked, and does not reappear over the card detail page
- [ ] Set rows and card tiles show a pointer cursor on hover
