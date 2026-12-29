"""Backfill for stored "A-" Arena card names (``magic-collector backfill-a-prefix``).

Safe to run more than once. Cards Scryfall still serves are re-fetched by id;
the rest are repaired in place from their stored data.
"""

import json
import sqlite3
from typing import Any

from magic_collector import db
from magic_collector.domain.card_names import normalize_card_faces, normalize_card_name
from magic_collector.services.catalog_sync import fetch_card_record, store_card


def _card_needs_a_prefix_fix(name: str | None, card_faces_json: str | None) -> bool:
    """True when the stored card name or any stored face name carries "A-"."""
    if normalize_card_name(name or "") != (name or ""):
        return True
    if not card_faces_json:
        return False
    try:
        faces = json.loads(card_faces_json)
    except (json.JSONDecodeError, TypeError):
        raw = str(card_faces_json)
        return raw.lstrip().startswith("A-") or " A-" in raw
    if isinstance(faces, list):
        return any(
            isinstance(face, dict)
            and normalize_card_name(face.get("name") or "") != (face.get("name") or "")
            for face in faces
        )
    return False


def backfill_a_prefix_cards() -> dict[str, Any]:
    """Re-fetch stored cards whose names still carry the "A-" prefix by Scryfall id.

    Each affected row is re-fetched through the Scryfall client and stored
    through the normalized single-card ingest path (``store_card``), which
    corrects the name, card_faces and all card data while preserving the row's
    original created_at. When Scryfall no longer serves the card (Arena "A-"
    cards answer 404), the stored row is repaired in place: its name and face
    names are normalized and all stored data (images, text, timestamps) kept.
    Legacy deck card names referencing the old "A-" name are normalized too
    (merging duplicates). Idempotent: a second run finds nothing left to fetch
    or write.
    """
    conn = db.get_raw_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id, created_at, name, card_faces FROM cards "
        "WHERE name LIKE 'A-%' OR card_faces LIKE '%A-%'"
    )
    affected = [row for row in cursor.fetchall() if _card_needs_a_prefix_fix(row[2], row[3])]
    cursor.execute(
        "SELECT id, deck_id, card_name, quantity, is_sideboard "
        "FROM deck_cards WHERE card_name LIKE 'A-%'"
    )
    deck_rows = cursor.fetchall()
    conn.close()

    refetched = 0
    repaired = 0
    failed = []
    for card_id, created_at, name, faces_json in affected:
        card_data = fetch_card_record(card_id)
        if card_data:
            store_card(card_data)
            # Keep the original timestamp so the row is corrected in place without
            # changing best-card tie-breaking.
            if created_at:
                conn = db.get_raw_connection()
                conn.execute("UPDATE cards SET created_at = ? WHERE id = ?", (created_at, card_id))
                conn.commit()
                conn.close()
            refetched += 1
            continue

        # Scryfall has no record of this card: normalize the stored row in place.
        new_name = normalize_card_name(name or "")
        new_faces = faces_json
        if faces_json:
            try:
                faces = json.loads(faces_json)
            except (json.JSONDecodeError, TypeError):
                faces = None
            if isinstance(faces, list):
                new_faces = json.dumps(normalize_card_faces(faces))
            else:
                new_faces = normalize_card_name(faces_json)
        conn = db.get_raw_connection()
        try:
            conn.execute(
                "UPDATE cards SET name = ?, card_faces = ? WHERE id = ?",
                (new_name, new_faces, card_id),
            )
            conn.commit()
            repaired += 1
        except sqlite3.Error:
            failed.append(card_id)
        finally:
            conn.close()

    updated = refetched + repaired

    deck_cards_updated = 0
    if deck_rows:
        conn = db.get_raw_connection()
        cursor = conn.cursor()
        for row_id, deck_id, old_name, quantity, is_sideboard in deck_rows:
            new_name = normalize_card_name(old_name)
            if new_name == old_name:
                continue
            existing = cursor.execute(
                "SELECT id FROM deck_cards WHERE deck_id = ? AND card_name = ? "
                "AND is_sideboard = ? AND id != ?",
                (deck_id, new_name, is_sideboard, row_id),
            ).fetchone()
            if existing:
                cursor.execute(
                    "UPDATE deck_cards SET quantity = quantity + ? WHERE id = ?",
                    (quantity, existing[0]),
                )
                cursor.execute("DELETE FROM deck_cards WHERE id = ?", (row_id,))
            else:
                cursor.execute(
                    "UPDATE deck_cards SET card_name = ? WHERE id = ?", (new_name, row_id)
                )
            deck_cards_updated += 1
        conn.commit()
        conn.close()

    return {
        "updated": updated,
        "refetched": refetched,
        "repaired": repaired,
        "failed": failed,
        "deck_cards_updated": deck_cards_updated,
    }
