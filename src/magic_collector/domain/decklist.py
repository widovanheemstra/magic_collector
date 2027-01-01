"""Parsing of pasted deck lists and Bulk Add lines."""

import re
from typing import NotRequired, TypedDict

from magic_collector.domain.card_names import normalize_card_name


class DeckLine(TypedDict):
    """One parsed deck-list line."""

    name: str | None
    quantity: int
    is_commander: NotRequired[bool]
    """Set (True) on the lines of a ``Commander`` section only."""


class BulkAddLine(TypedDict):
    """One parsed Bulk Add line."""

    quantity: int
    name_part: str
    set_code: str | None
    collector_number: str | None
    is_foil: bool


BULK_ADD_QTY_RE = re.compile(r"^(\d+)\s+(.*)$")
# A trailing "(SET)" or "(SET) 123" after the name, as card sites export it. Only a
# code without spaces, so a name like "B.F.M. (Big Furry Monster)" is kept whole.
DECKLIST_PRINTING_RE = re.compile(r"\s+\([A-Za-z0-9]{2,6}\)(?:\s+\S+)?$")
# A section header of a pasted list: "Commander", "Commander:", "// Commander",
# "Deck", "Main deck", "Mainboard", "Sideboard", ... with an optional "(N)" count,
# as card sites export them. A header is never a card name (no card has these names).
DECKLIST_HEADER_RE = re.compile(
    r"^(?://\s*)?(commanders?|deck|main|main\s*deck|mainboard|sideboard|side\s*board"
    r"|companion|maybeboard)\s*(?:\(\d+\))?\s*:?$",
    re.IGNORECASE,
)


def parse_decklist_text(text: str) -> list[DeckLine]:
    """Parse decklist text ('4 Lightning Bolt' per line) into name/quantity dicts.

    Lines starting with ``//`` are comments (an exported list has them), and a
    trailing set code with an optional collector number is ignored. Section
    headers (``DECKLIST_HEADER_RE``) are never card names; the lines under a
    ``Commander`` header, up to the next header, get ``is_commander``.
    """
    cards: list[DeckLine] = []
    if not text.strip():
        return cards

    in_commander = False
    for raw_line in text.strip().split("\n"):
        line = DECKLIST_PRINTING_RE.sub("", raw_line.strip())
        header = DECKLIST_HEADER_RE.match(line)
        if header:
            in_commander = header.group(1).lower().startswith("commander")
            continue
        if not line or line.startswith("//"):
            continue

        parts = line.split(" ", 1)
        parsed: DeckLine
        if len(parts) == 2 and parts[0].isdigit():
            try:
                quantity = int(parts[0])
            except ValueError:
                # isdigit() accepts characters int() rejects: treat the line as a name.
                parsed = {"name": normalize_card_name(line), "quantity": 1}
            else:
                card_name = normalize_card_name(parts[1].strip())
                if not card_name:
                    continue
                parsed = {"name": card_name, "quantity": quantity}
        else:
            # No quantity given: the whole line is the card name, quantity 1.
            parsed = {"name": normalize_card_name(line), "quantity": 1}
        if in_commander:
            parsed["is_commander"] = True
        cards.append(parsed)

    return cards


def parse_bulk_add_line(line: str | None) -> BulkAddLine | None:
    """Parse one Bulk Add line: '[qty] Name [(SET)] [number] [*F*]'.

    Returns None for blank/comment lines, else a dict with quantity, name_part,
    set_code, collector_number and is_foil.
    """
    line = (line or "").strip()
    if not line or line.startswith("#"):
        return None
    is_foil = "*F*" in line
    line = line.replace("*F*", "").strip()

    quantity = 1
    m = BULK_ADD_QTY_RE.match(line)
    if m:
        qty = int(m.group(1))
        if qty <= 0:
            return None
        quantity = qty
        line = m.group(2).strip()

    set_code = None
    number = None
    m = re.match(r"^(.*)\s+\(([A-Za-z0-9]+)\)\s*([0-9]*)\s*$", line)
    if m and m.group(1).strip():
        name_part = m.group(1).strip()
        set_code = m.group(2).upper()
        number = m.group(3) or None
    else:
        name_part = line
    if not name_part or not re.search(r"[A-Za-z]", name_part):
        return None
    return {
        "quantity": quantity,
        "name_part": name_part,
        "set_code": set_code,
        "collector_number": number,
        "is_foil": is_foil,
    }
