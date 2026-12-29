"""Pure price rules. The 24-hour price refresh rule (Scryfall updates prices once a day).

Timestamps are UTC ISO-8601 strings stored in ``cards.prices_updated_at``.
"""

import json
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime, timedelta

from magic_collector.domain.card_names import normalize_card_name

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


def price_from_json(
    prices_json: str | None, is_foil: bool = False, currency: str = "USD"
) -> float | None:
    """Extract the appropriate price from a prices JSON blob (foil/non-foil, USD/EUR)."""
    if not prices_json:
        return None
    currency_key = "eur" if currency == "EUR" else "usd"
    try:
        prices = json.loads(prices_json)
        if is_foil:
            # For foil cards, try the foil price first, then fall back to non-foil
            price = prices.get(f"{currency_key}_foil") or prices.get(currency_key)
        else:
            price = prices.get(currency_key)
        return float(price) if price else None
    except (json.JSONDecodeError, ValueError, TypeError, AttributeError):
        return None


def resolve_card_price(
    own_prices_json: str | None,
    twin_prices_json: str | None = None,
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


def twin_lookup_name(card_name: str | None) -> str | None:
    """The normalized name under which a card's paper twin is stored, or None."""
    return normalize_card_name(card_name) if card_name else None


def price_from_twins(
    prices_json: str | None,
    twin_prices: Sequence[str],
    is_foil: bool = False,
    currency: str = "USD",
) -> float | None:
    """The first price found among the twins' prices, skipping the card's own row.

    ``twin_prices`` holds the prices blobs of other cards with the same
    normalized name, best match first.
    """
    for twin in twin_prices:
        if twin == prices_json:
            continue  # the card's own row
        price = resolve_card_price(prices_json, twin, is_foil, currency)
        if price is not None:
            return price
    return None
