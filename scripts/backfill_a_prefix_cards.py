#!/usr/bin/env python3
"""One-time backfill for stored "A-" Arena card names and data.

Re-fetches every card whose stored name (or card face name) still carries the
"A-" prefix from Scryfall by id, through the normalized single-card ingest
path, and normalizes legacy deck card names. Safe to run more than once.
"""

from magic_collector import create_app
from magic_collector.legacy import backfill_a_prefix_cards

if __name__ == "__main__":
    create_app()  # configures the database from Settings
    result = backfill_a_prefix_cards()
    print(
        f"Backfilled {result['updated']} card(s): "
        f"{result['refetched']} refreshed from Scryfall, "
        f"{result['repaired']} repaired in place from stored data; "
        f"{len(result['failed'])} failed; "
        f"{result['deck_cards_updated']} legacy deck card name(s) normalized."
    )
    if result["failed"]:
        print("Failed ids:", ", ".join(result["failed"]))
