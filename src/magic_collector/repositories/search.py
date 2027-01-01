"""Card search queries built with SQLAlchemy (no SQLite-only SQL, decision D10).

Case-insensitive matching uses ``ilike``. Three filters cannot be expressed
portably over the JSON text columns (symbol-normalized card text, the abilities
fallback to card text, and price bounds), so they run on a short candidate
list in Python after the portable SQL conditions narrowed it down.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, Select, case, func, not_, or_, select
from sqlalchemy.orm import Session

from magic_collector.domain.mana import COLOR_ORDER
from magic_collector.domain.search_text import normalize_search_text
from magic_collector.models import Card, CardKeyword, CardSet, CollectionEntry
from magic_collector.repositories.ownership import pool_of
from magic_collector.schemas.requests import SearchQuery


def like_pattern(text: str) -> str:
    """Wrap text in ``%...%`` for LIKE, escaping backslash, ``%`` and ``_`` wildcards."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def color_filter_parts(colors: Sequence[str], color_mode: str) -> tuple[list[str], list[str], bool]:
    """Describe a colour-identity filter as ``(included, excluded, colorless_only)``.

    Exact mode: the identity is exactly the selection, so every selected WUBRG
    colour is required and every other colour excluded; C alone means an empty
    identity. Commander mode is subset: every colour NOT selected is excluded,
    so colourless cards fit any selection. No selection filters nothing.
    """
    if not colors:
        return [], [], False
    wubrg = [color for color in colors if color != "C"]
    excluded = [color for color in COLOR_ORDER if color not in wubrg]
    if color_mode == "commander":
        return [], excluded, False
    return wubrg, excluded, "C" in colors


def _qty(is_foil: bool) -> ColumnElement[int]:
    return func.coalesce(
        func.sum(case((CollectionEntry.is_foil.is_(is_foil), CollectionEntry.quantity), else_=0)),
        0,
    )


def _conditions(query: SearchQuery, owner: int | None) -> list[ColumnElement[bool]]:
    """The filters SQL can apply portably."""
    conds: list[ColumnElement[bool]] = []
    if query.q:
        pattern = like_pattern(query.q)
        conds.append(
            or_(
                Card.name.ilike(pattern, escape="\\"),
                Card.type_line.ilike(pattern, escape="\\"),
                Card.oracle_text.ilike(pattern, escape="\\"),
            )
        )
    if query.sets:
        conds.append(Card.set_code.in_(query.sets))
    if query.rarities:
        conds.append(Card.rarity.in_(query.rarities))
    if query.cmc is not None:
        conds.append(Card.cmc == query.cmc)
    if query.card_name:
        conds.append(Card.name.ilike(like_pattern(query.card_name), escape="\\"))
    if query.card_type:
        conds.append(Card.type_line.ilike(like_pattern(query.card_type), escape="\\"))
    included, excluded, colorless = color_filter_parts(query.colors, query.color_mode)
    for color in included:
        conds.append(Card.color_identity.like(f'%"{color}"%'))
    for color in excluded:
        conds.append(not_(func.coalesce(Card.color_identity, "[]").like(f'%"{color}"%')))
    if colorless:
        conds.append(or_(Card.color_identity.is_(None), Card.color_identity.in_(["", "[]"])))
    if query.owned:
        conds.append(
            select(CollectionEntry.id)
            .where(CollectionEntry.card_id == Card.id, pool_of(owner))
            .correlate(Card)
            .exists()
        )
    return conds


def _needs_python(query: SearchQuery) -> bool:
    return bool(
        query.card_text
        or query.abilities
        or query.price_min is not None
        or query.price_max is not None
    )


def _price_matcher(query: SearchQuery, price_key: str) -> Callable[[Any], bool]:
    low, high = query.price_min, query.price_max

    def matches(prices: Any) -> bool:
        if low is None and high is None:
            return True
        try:
            price = float(prices[price_key]) if isinstance(prices, dict) else None
        except (KeyError, TypeError, ValueError):
            price = None
        if price is None:
            return False  # a missing price never satisfies a bound
        return (low is None or price >= low) and (high is None or price <= high)

    return matches


def _candidate_ids(
    session: Session, query: SearchQuery, price_key: str, owner: int | None
) -> list[str]:
    """Ids passing every filter, in result order, when some filter needs Python."""
    keyword_match = (
        select(CardKeyword.card_id)
        .where(
            CardKeyword.card_id == Card.id,
            CardKeyword.keyword.ilike(
                like_pattern(normalize_search_text(query.abilities)), escape="\\"
            ),
        )
        .correlate(Card)
        .exists()
    )
    any_keyword = (
        select(CardKeyword.card_id).where(CardKeyword.card_id == Card.id).correlate(Card).exists()
    )
    rows = session.execute(
        select(Card.id, Card.oracle_text, Card.prices, keyword_match, any_keyword)
        .where(*_conditions(query, owner))
        .order_by(func.lower(Card.name), Card.id)
    )
    text = normalize_search_text(query.card_text)
    ability = normalize_search_text(query.abilities)
    price_ok = _price_matcher(query, price_key)
    ids: list[str] = []
    for card_id, oracle_text, prices, kw_match, kw_any in rows:
        normalized = normalize_search_text(oracle_text)
        if text and text not in normalized:
            continue
        if ability and not (kw_match or (not kw_any and ability in normalized)):
            continue
        if not price_ok(prices):
            continue
        ids.append(card_id)
    return ids


@dataclass(frozen=True)
class SearchPage:
    """One page of results: the total match count and ``(card, non-foil, foil)`` rows."""

    total: int
    rows: list[tuple[Card, int, int]]


def _with_quantities(
    session: Session, where: Sequence[ColumnElement[bool]], owner: int | None
) -> Any:
    return (
        select(Card, _qty(False), _qty(True))
        .outerjoin(CollectionEntry, (CollectionEntry.card_id == Card.id) & pool_of(owner))
        .where(*where)
        .group_by(Card.id)
    )


def search_cards(
    session: Session,
    query: SearchQuery,
    *,
    price_key: str,
    page: int,
    per_page: int,
    owner: int | None,
) -> SearchPage:
    """Run a search and return one page of cards with their pool quantities."""
    if _needs_python(query):
        ids = _candidate_ids(session, query, price_key, owner)
        page_ids = ids[(page - 1) * per_page : page * per_page]
        if not page_ids:
            return SearchPage(len(ids), [])
        found = {
            card.id: (card, int(regular), int(foil))
            for card, regular, foil in session.execute(
                _with_quantities(session, [Card.id.in_(page_ids)], owner)
            )
        }
        return SearchPage(len(ids), [found[i] for i in page_ids if i in found])

    conds = _conditions(query, owner)
    total = session.scalar(select(func.count()).select_from(Card).where(*conds)) or 0
    rows = session.execute(
        _with_quantities(session, conds, owner)
        .order_by(func.lower(Card.name), Card.id)
        .limit(per_page)
        .offset((page - 1) * per_page)
    ).all()
    return SearchPage(total, [(card, int(regular), int(foil)) for card, regular, foil in rows])


def picker_matches(
    session: Session, text: str, limit: int, *, owner: int | None
) -> list[tuple[Card, int]]:
    """Cards whose name or type line contains ``text``, with copies owned, by name."""
    pattern = like_pattern(text)
    rows = session.execute(
        select(Card, _qty(False) + _qty(True))
        .outerjoin(CollectionEntry, (CollectionEntry.card_id == Card.id) & pool_of(owner))
        .where(
            or_(
                Card.name.ilike(pattern, escape="\\"),
                Card.type_line.ilike(pattern, escape="\\"),
            )
        )
        .group_by(Card.id)
        .order_by(func.lower(Card.name), Card.id)
        .limit(limit)
    ).all()
    return [(card, int(owned)) for card, owned in rows]


def set_picker_statement(*, owner: int | None) -> Select[str | None, str | None, bool]:
    """Every set as ``(code, name, owned)`` ordered by name; owned means a card of it is in the pool.

    The owned flag comes from one uncorrelated ``IN`` over the pool's set codes, so
    the pool is read once, not once per set (ADR 0010).
    """
    owned_codes = (
        select(Card.set_code)
        .join(CollectionEntry, CollectionEntry.card_id == Card.id)
        .where(pool_of(owner), Card.set_code.is_not(None))
    )
    return (
        select(CardSet.code, CardSet.name, CardSet.code.in_(owned_codes))
        .where(CardSet.code.is_not(None))
        .order_by(CardSet.name)
    )


def set_picker_rows(session: Session, *, owner: int | None) -> list[tuple[str, str, bool]]:
    """Every set as ``(code, name, owned)``; owned means a card of it is in the pool."""
    rows = session.execute(set_picker_statement(owner=owner)).all()
    return [(code, name or code, bool(flag)) for code, name, flag in rows if code]


def keywords_by_card(session: Session, card_ids: Sequence[str]) -> dict[str, list[str]]:
    """Keyword abilities per card id."""
    result: dict[str, list[str]] = {}
    if not card_ids:
        return result
    for card_id, keyword in session.execute(
        select(CardKeyword.card_id, CardKeyword.keyword).where(CardKeyword.card_id.in_(card_ids))
    ):
        result.setdefault(card_id, []).append(keyword)
    return result


__all__ = [
    "SearchPage",
    "color_filter_parts",
    "keywords_by_card",
    "like_pattern",
    "picker_matches",
    "search_cards",
    "set_picker_rows",
    "set_picker_statement",
]
