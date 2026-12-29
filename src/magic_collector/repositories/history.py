"""Append-only history tables: legalities, keywords and prices per card."""

from collections.abc import Iterable, Mapping
from typing import Any

from sqlalchemy import delete
from sqlalchemy.orm import Session

from magic_collector.models import CardKeyword, CardLegalityHistory, CardPriceHistory


def save_legalities_history(
    session: Session, card_id: str, legalities: Mapping[str, Any] | None
) -> None:
    """Append one legality row per format. The caller commits."""
    if not legalities or not isinstance(legalities, dict):
        return
    session.add_all(
        CardLegalityHistory(card_id=card_id, format_name=fmt, legality_status=status)
        for fmt, status in legalities.items()
    )


def save_card_keywords(session: Session, card_id: str, keywords: Iterable[Any] | None) -> None:
    """Replace a card's keyword abilities in ``card_keywords``. The caller commits."""
    if not card_id:
        return
    session.execute(delete(CardKeyword).where(CardKeyword.card_id == card_id))
    names = {str(keyword).strip() for keyword in keywords or []}
    session.add_all(CardKeyword(card_id=card_id, keyword=name) for name in sorted(names) if name)


def _currency_of(price_type: str) -> str:
    lowered = price_type.lower()
    if "usd" in lowered:
        return "USD"
    if "eur" in lowered:
        return "EUR"
    if "tix" in lowered:
        return "TIX"
    return "Unknown"


def save_prices_history(session: Session, card_id: str, prices: Mapping[str, Any] | None) -> None:
    """Append one price row per non-null price type. The caller commits."""
    if not prices or not isinstance(prices, dict):
        return
    session.add_all(
        CardPriceHistory(
            card_id=card_id,
            price_type=price_type,
            price_value=str(price_value),
            currency=_currency_of(price_type),
        )
        for price_type, price_value in prices.items()
        if price_value is not None
    )
