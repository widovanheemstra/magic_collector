"""The 24-hour price refresh rule (Scryfall updates prices once a day).

Timestamps are UTC ISO-8601 strings stored in ``cards.prices_updated_at``.
"""
from datetime import datetime, timedelta, timezone

PRICE_REFRESH_INTERVAL = timedelta(hours=24)


def utc_now_iso():
    return datetime.now(timezone.utc).isoformat()


def _parse(timestamp):
    if not timestamp:
        return None
    try:
        parsed = datetime.fromisoformat(timestamp)
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def is_price_fresh(timestamp):
    """True when prices were refreshed less than 24 h ago."""
    parsed = _parse(timestamp)
    return parsed is not None and datetime.now(timezone.utc) - parsed < PRICE_REFRESH_INTERVAL


def next_refresh_at(timestamps):
    """Earliest moment any of the given (fresh) timestamps becomes stale."""
    parsed = [p for p in map(_parse, timestamps) if p]
    return min(parsed) + PRICE_REFRESH_INTERVAL if parsed else None


def format_next_refresh(moment):
    return moment.strftime('%Y-%m-%d %H:%M UTC')


def prices_to_store(cursor, card_id, new_prices_json):
    """Apply the 24 h rule to one card being written to ``cards``.

    Returns ``(prices_json, prices_updated_at, kept)``. A card refreshed less
    than 24 h ago keeps its stored prices and timestamp (``kept`` is True);
    otherwise the new prices are used and stamped now.
    """
    row = cursor.execute(
        'SELECT prices, prices_updated_at FROM cards WHERE id = ?', (card_id,)
    ).fetchone()
    if row and is_price_fresh(row[1]):
        return row[0], row[1], True
    return new_prices_json, utc_now_iso(), False
