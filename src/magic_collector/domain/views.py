r"""Typed row shapes the services build and the domain rules sort (ticket 32).

They are ``TypedDict``\\s, so they stay plain dicts for the templates and the
JSON answers. ``Any`` is kept only for parsed JSON blobs from Scryfall
(legalities, image URIs, card faces), whose shape is open.
"""

from typing import Any, TypedDict


class CardView(TypedDict):
    """A card as the collection, set and search views show it (``services/card_views``)."""

    id: str
    name: str | None
    mana_cost: str | None
    cmc: float | None
    type_line: str | None
    oracle_text: str | None
    power: str | None
    toughness: str | None
    colors: Any  # parsed JSON list of colour letters (or legacy JSON text)
    color_identity: Any
    legalities: Any
    set_code: str | None
    set_name: str | None
    collector_number: str | None
    rarity: str | None
    artist: str | None
    image_uris: Any
    card_faces: Any
    qty_regular: int
    qty_foil: int
    price: float | None
    price_foil: float | None
    line_total: float
