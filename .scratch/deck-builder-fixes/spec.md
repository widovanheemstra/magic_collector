# Spec: Deck builder fixes (scrolling list, commander)

Status: done (feature/deck-builder-fixes)

## Problem

1. **Long deck lists push everything off screen.** On `/deck/<id>` the three-column body (`.mc-db-body`: add panel, list, preview/overview) grows with the list, and the whole page scrolls. The Main/Sideboard tabs and the card preview scroll out of view.
2. **The Commander identity check picks the wrong commander.** `domain/deck_rules.deck_warnings` treats "the first legendary creature in the main deck" as the commander, and the rows come sorted by name (`repositories/decks.py`, `order_by(DeckCard.is_sideboard, DeckCard.card_name)`). In the reported deck ("Suki Deck", commander Suki, Kyoshi Warrior, GW) the check picks Aang, the Last Airbender (W) and flags every green card.

## Solution

- Ticket 01: a viewport-fitting layout where the list, the add panel and the preview column each scroll on their own, and the tab bar stays on top.
- Ticket 02: the user marks the commander (at most two) explicitly. The identity check and the new commander warnings use that mark. Paste and export learn a `Commander` section.

## Decisions (grilling session, 2027-01-01)

- D1: The commander is stored explicitly, never guessed from the list.
- D2: Up to two commanders (partners, a background). The identity is the union. Partner-pair validity is not checked.
- D3: A marked commander shows in a "Commander" group at the top of the Main tab in every grouping mode, and counts toward the deck size.
- D4: Formats with a commander: `commander`, `paupercommander`, `predh`, `brawl`, `standardbrawl`, `duel`. `duel` (Duel Commander) is fixed to exactly 100 cards. `oathbreaker` is out of scope.
- D5: A legal commander:
  - commander / predh / duel / brawl / standardbrawl: a legendary creature, or a card whose oracle text says "can be your commander";
  - brawl / standardbrawl: legendary planeswalkers as well;
  - a Background as the second commander of a pair;
  - paupercommander: a creature with at least one *stored* printing at rarity uncommon (the local catalog only; the warning says so).
- D6: Warnings, never blocks. Any main-deck card can be marked. An illegal one gets a warning.
- D7: At most two marks (a third is refused with a notice). Moving a commander to the sideboard or removing it clears the mark. In a non-commander format the mark is kept, hidden and ignored.
- D8: Paste: `Commander`, `Commander:` or `// Commander` (any case) starts the commander section, which ends at the next header line (`Deck`, `Main`, `Mainboard`, `// Main deck`, `Sideboard`, ...). Header lines are never card names. Only the main-deck box reads it. Without a header, the first card of the main-deck box is the commander if it is a legal one. Only that first card, no partner guessing. Export writes a `// Commander` section before `// Main deck`.
- D9: No backfill of existing decks. The owner marks them by hand.
- D10: Scroll layout only at ≥1024 px wide and ≥ about 600 px tall. Below that, normal page scrolling with a sticky tab bar. Changed after review (owner): on a small window the deck's main card and stats follow the list, and the search comes last; the preview follows the hovered row only on a wide window with a mouse.
- D11: The mark control is a **shield** icon button in the row actions.

## Acceptance

- The reported deck, with Suki marked, gives no identity warning. With Aang marked, it flags the green cards.
- On a 1280×800 window with a 60+ row deck, the tabs and the preview stay visible while the list scrolls.
