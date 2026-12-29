"""Pure price rules. The 24-hour price refresh rule (Scryfall updates prices once a day).

Timestamps are UTC ISO-8601 strings stored in ``cards.prices_updated_at``.
"""

from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from magic_collector.domain.jsonfields import parse_json_or_none

PRICE_REFRESH_INTERVAL = timedelta(hours=24)


def utc_now_iso() -> str:
    """The current time as a UTC ISO-8601 string."""
    return datetime.now(UTC).isoformat()


def _parse(timestamp: str | None) -> datetime | None:
    if not timestamp:
        return None
    try:
        parsed = datetime.fromisoformat(timestamp)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def is_price_fresh(timestamp: str | None) -> bool:
    """True when prices were refreshed less than 24 h ago."""
    parsed = _parse(timestamp)
    return parsed is not None and datetime.now(UTC) - parsed < PRICE_REFRESH_INTERVAL


def next_refresh_at(timestamps: Iterable[str | None]) -> datetime | None:
    """Earliest moment any of the given (fresh) timestamps becomes stale."""
    parsed = [p for p in map(_parse, timestamps) if p]
    return min(parsed) + PRICE_REFRESH_INTERVAL if parsed else None


def format_next_refresh(moment: datetime) -> str:
    """Format a refresh moment for display, in UTC."""
    return moment.strftime("%Y-%m-%d %H:%M UTC")


def price_key(currency: str) -> str:
    """The Scryfall ``prices`` key of a display currency: ``"eur"`` for EUR, else ``"usd"``."""
    return "eur" if currency == "EUR" else "usd"


def price_from_json(prices_json: Any, is_foil: bool = False, currency: str = "USD") -> float | None:
    """Extract the appropriate price from a prices JSON blob, as text or already decoded (foil/non-foil, USD/EUR)."""
    if not prices_json:
        return None
    currency_key = price_key(currency)
    prices = parse_json_or_none(prices_json)
    if not isinstance(prices, dict):
        return None
    if is_foil:
        # For foil cards, try the foil price first, then fall back to non-foil
        price = prices.get(f"{currency_key}_foil") or prices.get(currency_key)
    else:
        price = prices.get(currency_key)
    try:
        return float(price) if price else None
    except (ValueError, TypeError):
        return None


def resolve_card_price(
    own_prices_json: Any,
    twin_prices_json: Any = None,
    is_foil: bool = False,
    currency: str = "USD",
) -> float | None:
    """Price from the card's own prices, falling back to its normalized twin's price.

    Arena rebalanced ("A-") cards have blank prices; once their names are
    normalized they share a name with the paper twin, whose prices fill in.
    """
    price = price_from_json(own_prices_json, is_foil, currency)
    if price is None and twin_prices_json:
        price = price_from_json(twin_prices_json, is_foil, currency)
    return price


def price_from_twins(
    prices_json: Any,
    twin_prices: Sequence[Any],
    is_foil: bool = False,
    currency: str = "USD",
) -> float | None:
    """The first price found among the twins' prices, skipping the card's own row.

    ``twin_prices`` holds the prices blobs of other cards with the same
    normalized name, best match first. A blob equal to the card's own is taken
    to be the card's own row and skipped.
    """
    for twin in twin_prices:
        if twin == prices_json:
            continue  # the card's own row
        price = resolve_card_price(prices_json, twin, is_foil, currency)
        if price is not None:
            return price
    return None


def line_total(
    price: float | None, quantity: int, price_foil: float | None, quantity_foil: int
) -> float:
    """Value of a card's non-foil and foil copies; a missing price counts as zero."""
    regular = price * quantity if price else 0
    foil = price_foil * quantity_foil if price_foil else 0
    return regular + foil
