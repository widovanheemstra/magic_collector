"""Shared card-name helpers.

Scryfall publishes Arena rebalanced cards with an "A-" prefix on the
card name (for example "A-Sorin, Imperious Bloodlord"); their prices are
blank and name lookups miss them. Every ingest path stores the normalized
name instead, and each face of a double-faced card is normalized too.
"""

from collections.abc import Iterable, Mapping
from typing import Any


def normalize_card_name(name: str | None) -> str | None:
    """Strip an "A-" prefix from a card name (each face of a combined name)."""
    if not name:
        return name
    return " // ".join(part[2:] if part.startswith("A-") else part for part in name.split(" // "))


def normalize_card_faces(card_faces: Iterable[Mapping[str, Any]] | None) -> list[dict[str, Any]]:
    """Return copies of Scryfall card_faces with every face name normalized."""
    normalized: list[dict[str, Any]] = []
    for face in card_faces or []:
        face_copy = dict(face)
        if "name" in face_copy:
            face_copy["name"] = normalize_card_name(face_copy.get("name") or "")
        normalized.append(face_copy)
    return normalized
