# 03: "A-" card name normalization & backfill

**What to build:** Cards whose Scryfall names carry an "A-" prefix (e.g. Kaldheim and M20 Arena printings) are stored under normalized names, their existing rows are corrected in place, and their values stop reading zero. Every path that adds a card verifies and normalizes the name, so the problem cannot return. Quick-find, deck values, and deck validation resolve these cards by name.

**Blocked by:** 01 (Test harness)

**Status:** ready-for-agent

- [ ] Name normalization strips the "A-" prefix from the stored name at every ingest path (single-card store, set bulk store, and both bulk loader scripts), including each face of double-faced cards
- [ ] A one-time backfill re-fetches the affected existing rows by Scryfall id and stores corrected names and data
- [ ] A card whose own prices are null falls back to its normalized twin's price in collection value, deck value, and display
- [ ] The add-card process verifies/normalizes names as cards are stored, with a test per ingest path
- [ ] Name-based lookups (quick-find, deck value, deck validation, autocomplete) find a formerly "A-" card by its normalized name
- [ ] The backfill is safe to run twice (idempotent)
