"""Perspectives: the ways the Collection page splits the pool into rows.

A perspective is set (the default), rarity, card type or color identity. This
module holds the pure rules: which row a card falls in, what the row is called
and the default order of the rows.
"""

from collections.abc import Iterable

PERSPECTIVES = ("set", "rarity", "type", "color")
PERSPECTIVE_LABELS = {
    "set": "Set",
    "rarity": "Rarity",
    "type": "Card type",
    "color": "Color identity",
}
DEFAULT_PERSPECTIVE = "set"

# Rarity tiers in their default order. Basic lands are their own "land" tier
# instead of common (see GLOSSARY.md, Rarity).
RARITY_TIERS = ("common", "uncommon", "rare", "mythic", "special", "bonus", "land")

MAIN_TYPES = (
    "Artifact",
    "Battle",
    "Creature",
    "Enchantment",
    "Instant",
    "Kindred",
    "Land",
    "Planeswalker",
    "Sorcery",
)
OTHER_TYPE = "Other"

WUBRG = "WUBRG"
_COLOR_NAMES = {
    "": "Colorless",
    "W": "White",
    "U": "Blue",
    "B": "Black",
    "R": "Red",
    "G": "Green",
    "WU": "Azorius",
    "WB": "Orzhov",
    "WR": "Boros",
    "WG": "Selesnya",
    "UB": "Dimir",
    "UR": "Izzet",
    "UG": "Simic",
    "BR": "Rakdos",
    "BG": "Golgari",
    "RG": "Gruul",
    "WUB": "Esper",
    "WUR": "Jeskai",
    "WUG": "Bant",
    "WBR": "Mardu",
    "WBG": "Abzan",
    "WRG": "Naya",
    "UBR": "Grixis",
    "UBG": "Sultai",
    "URG": "Temur",
    "BRG": "Jund",
    "WUBRG": "Five-color",
}


def perspective_or_default(value: str | None) -> str:
    """The perspective named by ``value``, or the default for anything unknown.

    Args:
        value: The ``?by=`` query parameter, possibly missing.

    Returns:
        One of :data:`PERSPECTIVES`.
    """
    return value if value in PERSPECTIVES else DEFAULT_PERSPECTIVE


def _faces(type_line: str | None) -> list[str]:
    return [face.strip() for face in (type_line or "").split("//") if face.strip()]


def _type_words(face: str) -> list[str]:
    """The supertypes and card types of one face (the part before the dash)."""
    for dash in ("—", " - "):
        face = face.split(dash, 1)[0]
    return face.split()


def is_basic_land(type_line: str | None) -> bool:
    """Whether the front face is a basic land (e.g. "Basic Snow Land — Forest").

    Args:
        type_line: The card's type line; double-faced cards join faces with "//".

    Returns:
        True when the front face has both the Basic supertype and the Land type.
    """
    faces = _faces(type_line)
    if not faces:
        return False
    words = _type_words(faces[0])
    return "Basic" in words and "Land" in words


def rarity_tier(rarity: str | None, type_line: str | None) -> str:
    """The rarity row a card falls in: its rarity, or "land" for a basic land.

    Args:
        rarity: The card's Scryfall rarity.
        type_line: The card's type line.

    Returns:
        A tier name; an unknown or missing rarity is returned as given ("" when missing).
    """
    if is_basic_land(type_line):
        return "land"
    return (rarity or "").lower()


def rarity_label(tier: str) -> str:
    """The row name of a rarity tier, e.g. "Mythic" or "Land".

    Args:
        tier: A value of :func:`rarity_tier`.

    Returns:
        The capitalized tier, or "Unknown" for an empty one.
    """
    return tier.capitalize() if tier else "Unknown"


def rarity_order(tier: str) -> int:
    """Default position of a rarity row: common first, land last, unknown after.

    Args:
        tier: A value of :func:`rarity_tier`.

    Returns:
        The sort position.
    """
    return RARITY_TIERS.index(tier) if tier in RARITY_TIERS else len(RARITY_TIERS)


def main_types(type_line: str | None) -> list[str]:
    """The main card types of a card, for the card type rows.

    Every face counts, supertypes and subtypes are ignored, and the old name
    "Tribal" reads as Kindred. A card without a main type is "Other".

    Args:
        type_line: The card's type line; double-faced cards join faces with "//".

    Returns:
        The main types in :data:`MAIN_TYPES` order, or ``["Other"]``.
    """
    found: set[str] = set()
    for face in _faces(type_line):
        for word in _type_words(face):
            word = "Kindred" if word == "Tribal" else word
            if word in MAIN_TYPES:
                found.add(word)
    return [t for t in MAIN_TYPES if t in found] or [OTHER_TYPE]


def type_order(card_type: str) -> tuple[int, str]:
    """Default position of a card type row: alphabetical, Other last.

    Args:
        card_type: A value of :func:`main_types`.

    Returns:
        The sort key.
    """
    return (1 if card_type == OTHER_TYPE else 0, card_type)


def color_key(identity: Iterable[str] | None) -> str:
    """The color combination of an identity in WUBRG order, "" for colorless.

    Args:
        identity: The card's color identity letters, in any order.

    Returns:
        The combination, e.g. "WU" for ["U", "W"]; letters outside WUBRG are dropped.
    """
    letters = {str(c).upper() for c in identity or []}
    return "".join(c for c in WUBRG if c in letters)


def color_name(key: str) -> str:
    """The common name of a color combination, e.g. "Azorius" or "Four-color (no W)".

    Args:
        key: A value of :func:`color_key`.

    Returns:
        The row name.
    """
    if len(key) == 4:
        missing = next(c for c in WUBRG if c not in key)
        return f"Four-color (no {missing})"
    return _COLOR_NAMES.get(key, key)


def color_order(key: str) -> tuple[int, tuple[int, ...]]:
    """Default position of a color row: by number of colors, then in WUBRG order.

    Args:
        key: A value of :func:`color_key`.

    Returns:
        The sort key.
    """
    return (len(key), tuple(WUBRG.index(c) for c in key))


def color_symbols(key: str) -> str:
    """The mana symbols of a combination, e.g. "{W}{U}", or "{C}" for colorless.

    Args:
        key: A value of :func:`color_key`.

    Returns:
        Mana-cost text for the ``mana_symbols`` filter.
    """
    return "".join("{" + c + "}" for c in key) or "{C}"
