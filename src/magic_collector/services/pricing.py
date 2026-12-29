"""Price lookups that fall back to a card's paper twin (same normalized name).

Pure rules live in ``domain/pricing.py``; this module adds the one query the
fallback needs. Arena rebalanced ("A-") cards have no price of their own.
"""

from collections.abc import Iterable
from typing import Any

from sqlalchemy.orm import Session

from magic_collector.domain.card_names import normalize_card_name
from magic_collector.domain.pricing import price_from_twins, resolve_card_price
from magic_collector.repositories import cards as cards_repo


def price_with_fallback(
    session: Session,
    card_name: str | None,
    prices: Any,
    is_foil: bool = False,
    currency: str = "USD",
) -> float | None:
    """A card's price; when its own prices are null, the normalized twin's price."""
    price = resolve_card_price(prices, None, is_foil, currency)
    normalized_name = normalize_card_name(card_name) if card_name else None
    if price is not None or not normalized_name:
        return price
    twins = cards_repo.twin_prices(session, normalized_name)
    return price_from_twins(prices, twins, is_foil, currency)


def rows_value(
    session: Session,
    rows: Iterable[tuple[str | None, Any, int | None, bool | None]],
    currency: str,
) -> float:
    """Total value of ``(name, prices, quantity, is_foil)`` rows."""
    value = 0.0
    for name, prices, quantity, is_foil in rows:
        price = price_with_fallback(session, name, prices, bool(is_foil), currency)
        if price and quantity:
            value += price * quantity
    return value
