# 02: The user marks the commander; the identity check uses it

**What to build:** A deck in a Commander-style format has up to two user-marked commanders. The color identity check and the new commander warnings use the marked cards instead of guessing "the first legendary creature" (which picks Aang over Suki because rows sort by name). Spec and decisions D1–D9, D11: `../spec.md`. Glossary: **Commander**, **Color identity**.

### Storage
- `schema.py`: `deck_cards.is_commander BOOLEAN NOT NULL DEFAULT FALSE` plus a reviewed Alembic revision (autogenerate, then review). **No backfill** (D9). The schema-vs-migration test must pass.
- `repositories/decks.py`: read the flag with the rows. Add a setter scoped by owner (another user's deck answers like a missing one). Clear the flag when a row moves to the sideboard or is removed (D7).

### Domain (`domain/deck_rules.py`, pure, tested in `tests/domain/`)
- `COMMANDER_FORMATS = {"commander", "paupercommander", "predh", "brawl", "standardbrawl", "duel"}` (D4).
- `_FORMAT_EXPECTATIONS`: move `duel` to `exact 100`.
- `is_legal_commander(fmt, type_line, oracle_text, rarities) -> bool` (D5):
  - legendary creature, or oracle text containing "can be your commander";
  - brawl / standardbrawl: legendary planeswalkers too;
  - paupercommander: a creature with `"uncommon"` among the stored printings' rarities;
  - a Background counts as legal when it is the second commander.
  - `CardInfoEntry` grows `oracle_text` and `rarities: set[str]`. `repositories/cards.legality_rows` returns them (the rarity of every stored printing). Double-faced cards: use the front face's type line and all faces' oracle text.
- `deck_warnings` with a commander format (replacing the current `fmt == "commander"` block):
  - no marked main-deck commander → `No commander chosen`;
  - each marked card that is not legal → `X is not a legal commander in <Format>`; for paupercommander `X is not a legal commander in Pauper Commander (no uncommon printing found)`;
  - identity = union of the marked cards' `color_identity` (D2); main cards outside it → `Outside the color identity of Suki, Kyoshi Warrior (GW): ...`, pairs `... of A + B (...)`. Keep the WUBRG letter order used elsewhere (`domain` has a WUBRG helper). Colorless → `colorless`.
  - The commander's own rows never count as outside.
- The domain takes the marks as input (e.g. a field on the rows). It does not read the order of the list.

### Paste and export (D8)
- `domain/decklist.parse_decklist_text`: header lines (`Commander`, `Commander:`, `// Commander`, `Deck`, `Main`, `Mainboard`, `Main deck`, `// Main deck`, `Sideboard`, `// Sideboard`; any case, optional `//` and trailing `:`) are never card names. Lines in the Commander section get `is_commander=True`. Keep the old `//` comment rule for other comments.
- Only the main-deck box sets commanders; the sideboard box ignores a Commander header.
- No header, and the format is a commander format: the first parsed card of the main-deck box is marked if it `is_legal_commander`, otherwise nothing (→ "No commander chosen"). Note: `services/decks.py` merges lines into a dict and sorts the names, so take "first" from the parse order **before** merging.
- This applies to every path that takes a pasted list: `/update_deck` (Paste list, which replaces the cards), `/api/deck/save_draft`, `/api/deck/draft_view` (a new, unsaved deck must keep its marks in the draft too), and `/add_deck` if it takes a list.
- `frontend/deck-builder/src/lib/export.ts`: write a `// Commander` section (the marked cards) before `// Main deck`, and leave them out of the main section. Test in `tests/js/deck-builder/`: export → parse gives the same commander.

### Deck builder UI
- A POST route to toggle the mark (e.g. `/api/deck/<id>/commander`, CSRF, owner-scoped, private). It returns the builder view. It refuses a third mark with a notice `A deck has at most two commanders` and refuses sideboard rows. Add it to `test_accounts.py` / `test_ownership.py` coverage.
- `services/deck_pages.builder_view`: expose `is_commander` per row and whether the format has commanders. Group the marked rows into a "Commander" group at the top of the Main tab in every group-by mode (D3). They still count in the main total.
- `ZoneList.svelte`: a **shield** button (D11) next to ★, only on main-deck rows and only in a commander format; `title`/`aria-label` "Make commander" / "Remove as commander", `aria-pressed`. The deck builder doesn't use the lucide global in its rows: inline lucide's `shield` SVG path in the Svelte markup (lucide is ISC, already vendored 0.577). No inline JS/CSS. Marked rows show the shield as pressed.
- In a non-commander format the flag is kept but hidden and ignored (D7).
- `npm run build` and commit `static/build/`; `npm run typecheck`; update `typings`/`globals.d.ts` for new JSON fields.

### Tests
Write the domain tests first (red):
- the reported Suki list with Suki marked → no identity warning;
- the same list with Aang marked → the green cards are flagged;
- a partner pair gives the union;
- no mark → "No commander chosen";
- Haru marked in Pauper Commander with only rare printings → the pauper warning;
- `duel` expects exactly 100.

Then web tests: the toggle route (a third mark refused, a sideboard row refused, another user's deck 404), move/remove clears the flag, paste with a header, paste without a header (first card legal / not legal), export round-trip.

### Docs
- `docs/user/features.md`: choosing a commander, the paste header, the warnings.
- `docs/dev/database.md`: the new column.
- `docs/dev/frontend.md`: if the builder view shape changes.
- `AGENTS.md` "Key tables" `decks, deck_cards` line: mention the commander flag.

**Blocked by:** None

**Status:** done

- [x] Migration adds `deck_cards.is_commander`; no backfill; schema test passes
- [x] Domain: commander formats, `is_legal_commander`, warnings as worded in D5/D6; `duel` = exactly 100
- [x] Reported Suki deck: Suki marked → no identity warning
- [x] Toggle route: max two, main deck only, owner-scoped, CSRF; move/remove clears the mark
- [x] Paste: Commander header honoured; no header → first card if legal; headers never become card names; works for drafts too
- [x] Export writes `// Commander`; round-trip test passes
- [x] Shield button and the "Commander" group in the builder; build output committed; typecheck passes
- [x] `uv run pytest`, `ruff`, `mypy` (strict layers) pass
- [x] Docs updated

## Comments

- 2027-01-01 (agent): implemented on `feature/deck-builder-fixes`. Deviations from the text above, on purpose:
  - The identity in the warning is in WUBRG order, as everywhere else in the app: Suki's is `(WG)`, not `(GW)`.
  - A Background is a legal commander whenever the deck has **two** commanders (`is_legal_commander(..., paired=True)`), not only as the *second* one: the rows come back in the order they were added, so "second" would depend on which card was added first.
  - `format_display_name` now gives "Pauper Commander", "Standard Brawl", "PreDH" and "Old School" (it gave "Paupercommander"), so every warning uses the same name.
  - `/add_deck` (JSON lines, no text) takes no commanders; not needed by the builder.
  - Commanders travel next to the `(name, quantity, is_sideboard)` lines as a list of names (`DraftViewRequest.commanders`, `DraftViewResponse.commanders`, `DraftDeckRequest.commanders`), so the line shapes stayed the same.
  - The shield shows on main-deck rows only in a commander format (`view.has_commander`); a marked row also shows a small filled shield before its name.
- Verified: the real "Suki Deck" (id 78), on a migrated copy of the database with Suki marked, has no warnings, and Suki is in the Commander group. `/deck/78` renders in 46 ms.
- **Not checked in a browser**: the shield button, the draft flow (mark on a new deck, then Save) and Export. See the pick-up notes.
- 2027-01-01 (owner): browser checks done and work (shield button, draft flow, export).
