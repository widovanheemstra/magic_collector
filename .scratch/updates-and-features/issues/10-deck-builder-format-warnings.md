# 10: Deck Builder — format dropdown & playability warnings

**What to build:** In the deck creation/edit flow, the deck format becomes a dropdown of formats drawn from the legality data the app already stores (no more free text). While building, the app shows non-blocking warnings: a card banned in the selected format, a card count that does not match the format's expectation, and — for Commander — cards outside the commander's color identity. Saving is always allowed; warnings never fight the user mid-build.

**Blocked by:** 09 (Menu restructure with Deck Builder entry)

**Status:** ready-for-agent

- [ ] Format is a dropdown whose options come from stored per-format legality data (existing decks with free-text formats still render)
- [ ] Selecting a format shows warnings for banned cards in the deck
- [ ] Card-count mismatch against the format's expectation is flagged (with sensible handling for formats whose expectations vary, e.g. Commander)
- [ ] Commander color-identity violations are flagged
- [ ] Warnings render visibly but saving is never blocked
- [ ] Warning logic is computed server-side and covered by tests with fixture decks per warning type
- [ ] Deck list/detail pages still show the format as before
