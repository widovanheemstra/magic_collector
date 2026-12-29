"""Card rows shaped for the templates: images, faces and prices in both finishes."""

from sqlalchemy.orm import Session

from magic_collector.domain.pricing import line_total
from magic_collector.domain.views import CardView
from magic_collector.models import Card
from magic_collector.services.pricing import price_with_fallback


def card_view(
    session: Session, card: Card, qty_regular: int = 0, qty_foil: int = 0, currency: str = "USD"
) -> CardView:
    """A card as a dict for the collection and set views.

    Carries the resolved image and face data, the owned quantities and both
    finishes' prices (with the twin fallback), plus the line total.
    """
    price = price_with_fallback(session, card.name, card.prices, False, currency)
    price_foil = price_with_fallback(session, card.name, card.prices, True, currency)
    return {
        "id": card.id,
        "name": card.name,
        "mana_cost": card.mana_cost,
        "cmc": card.cmc,
        "type_line": card.type_line,
        "oracle_text": card.oracle_text,
        "power": card.power,
        "toughness": card.toughness,
        "colors": card.colors,
        "color_identity": card.color_identity,
        "legalities": card.legalities,
        "set_code": card.set_code,
        "set_name": card.set_name,
        "collector_number": card.collector_number,
        "rarity": card.rarity,
        "artist": card.artist,
        "image_uris": card.image_uris or None,
        "card_faces": card.card_faces or None,
        "qty_regular": qty_regular,
        "qty_foil": qty_foil,
        "price": price,
        "price_foil": price_foil,
        "line_total": line_total(price, qty_regular, price_foil, qty_foil),
    }
