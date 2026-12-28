# 10: Deck Builder — format dropdown & playability warnings

**What to build:** In the deck creation/edit flow, the deck format becomes a dropdown of formats drawn from the legality data the app already stores (no more free text). While building, the app shows non-blocking warnings: a card banned in the selected format, a card count that does not match the format's expectation, and — for Commander — cards outside the commander's color identity. Saving is always allowed; warnings never fight the user mid-build.

**Blocked by:** 09 (Menu restructure with Deck Builder entry)

**Status:** done

- [x] Format is a dropdown whose options come from stored per-format legality data (existing decks with free-text formats still render)
- [x] Selecting a format shows warnings for banned cards in the deck
- [x] Card-count mismatch against the format's expectation is flagged (with sensible handling for formats whose expectations vary, e.g. Commander)
- [x] Commander color-identity violations are flagged
- [x] Warnings render visibly but saving is never blocked
- [x] Warning logic is computed server-side and covered by tests with fixture decks per warning type
- [x] Deck list/detail pages still show the format as before


## Comments

### 2026-12-28 — completed

- Format dropdown options are derived from stored card legalities / legality history; existing free-text formats stay selectable and render unchanged.
- Server-side warnings: banned cards for the selected format, card-count expectation (60-card minimums, 40-card limited, exactly 100 for Commander), and Commander cards outside the commander's color identity (first legendary creature in the main deck).
- Warnings render in the deck overview panel and never block saving.
- Added tests in `tests/test_decks.py` with fixture decks per warning type; `uv run pytest` → **126 passed**.
- Review fixes: live warnings preview endpoint (`/api/deck/<id>/warnings`) refreshed on card edits and format selection (no save needed); Brawl/Oathbreaker/Standard Brawl and Pauper Commander count expectations; deterministic banned lookup across printings; tests consolidated into the `test_decks.py` surface.
