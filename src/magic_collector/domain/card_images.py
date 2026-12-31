"""Which card a tile image came from.

Scryfall image URLs carry the card's id in the path
(``https://cards.scryfall.io/art_crop/front/a/b/<uuid>.jpg?123``). A deck or
binder tile that shows such an image remembers the card, so views can credit
the artist next to the art crop (Scryfall terms C8/C9).
"""

import re
from typing import Any

_SCRYFALL_IMAGE = re.compile(
    r"^https?://(?:cards|img)\.scryfall\.(?:io|com)/[^?#]*?/"
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.[a-z]+(?:[?#].*)?$",
    re.IGNORECASE,
)


def card_id_from_image_url(url: str | None) -> str | None:
    """Return the Scryfall card id in an image URL, or None for any other URL."""
    if not url:
        return None
    match = _SCRYFALL_IMAGE.match(url.strip())
    return match.group(1).lower() if match else None


def image_credit_line(artist: str | None) -> str:
    """The credit for an image that came from a card (Scryfall terms C9).

    Args:
        artist: The card's artist, when known.

    Returns:
        "Illustrated by <artist> · © Wizards of the Coast", or only the copyright.
    """
    return (
        f"Illustrated by {artist} · © Wizards of the Coast" if artist else "© Wizards of the Coast"
    )


def is_full_card_image(url: str | None) -> bool:
    """True when the URL is a Scryfall card image that is not an art crop.

    Such an image shows the whole card, so a tile must scale it, never crop it.
    """
    return url is not None and card_id_from_image_url(url) is not None and "/art_crop/" not in url


def card_image_uris(
    image_uris: dict[str, str] | None, card_faces: list[dict[str, Any]] | None
) -> dict[str, str]:
    """The image URLs to show for a card: its own, else its first face's.

    Double-faced cards carry ``image_uris`` on each face instead of on the card.
    """
    if image_uris:
        return image_uris
    if card_faces:
        return card_faces[0].get("image_uris") or {}
    return {}
