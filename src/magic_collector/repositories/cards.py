"""Queries for the Scryfall mirror: sets, cards, pricing twins and printings.

Owned data (the pool quantities joined in here) is scoped to the ``owner``
argument (ticket 29, decision D21); an anonymous visitor owns nothing. No SQLite-specific SQL
(decision D10): only portable ``select``, ``func``, ``case`` and ``session.get``.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import ColumnElement, Result, case, func, or_, select
from sqlalchemy.orm import Session

from magic_collector.models import Card, CardLegalityHistory, CardSet, CollectionEntry
from magic_collector.repositories.ownership import pool_of


def _rows(result: Result[Any]) -> list[tuple[Any, ...]]:
    return [tuple(row) for row in result]


# Prefer a printing that has images, then the most recently stored one.
_PRINTING_ORDER = (
    case((or_(Card.image_uris.is_(None), Card.image_uris == ""), 1), else_=0),
    Card.created_at.desc(),
)


def _qty(is_foil: bool) -> ColumnElement[int]:
    return func.coalesce(
        func.sum(case((CollectionEntry.is_foil.is_(is_foil), CollectionEntry.quantity), else_=0)),
        0,
    )


# --- Sets -------------------------------------------------------------------


def get_set_by_code(session: Session, code: str) -> CardSet | None:
    """The set with this code, or None."""
    return session.scalar(select(CardSet).where(CardSet.code == code))


def list_sets(session: Session) -> Sequence[CardSet]:
    """Every set, newest first."""
    return session.scalars(select(CardSet).order_by(CardSet.released_at.desc())).all()


def recent_sets(session: Session, limit: int) -> Sequence[tuple[CardSet, int]]:
    """The newest sets with the number of their cards stored locally."""
    synced = (
        select(func.count())
        .where(Card.set_code == CardSet.code)
        .correlate(CardSet)
        .scalar_subquery()
    )
    rows = session.execute(
        select(CardSet, synced).order_by(CardSet.released_at.desc(), CardSet.name).limit(limit)
    ).all()
    return [(row[0], row[1]) for row in rows]


def synced_counts(session: Session) -> dict[str | None, int]:
    """Stored card count per set code."""
    rows = session.execute(select(Card.set_code, func.count()).group_by(Card.set_code)).all()
    return {code: count for code, count in rows}


def owned_counts_by_set(
    session: Session, *, owner: int | None
) -> dict[str | None, tuple[int, int]]:
    """``{set_code: (unique printings owned, copies owned)}`` from the pool."""
    rows = session.execute(
        select(
            Card.set_code,
            func.count(func.distinct(Card.id)),
            func.coalesce(func.sum(CollectionEntry.quantity), 0),
        )
        .join(CollectionEntry, CollectionEntry.card_id == Card.id)
        .where(pool_of(owner))
        .group_by(Card.set_code)
    ).all()
    return {code: (unique, qty) for code, unique, qty in rows}


# --- Cards ------------------------------------------------------------------


def get_card(session: Session, card_id: str) -> Card | None:
    """The card with this id, or None."""
    return session.get(Card, card_id)


def count_cards(session: Session) -> int:
    """Number of cards stored locally."""
    return session.scalar(select(func.count()).select_from(Card)) or 0


def count_cards_in_set(session: Session, set_code: str) -> int:
    """Number of cards of a set stored locally."""
    return session.scalar(select(func.count()).where(Card.set_code == set_code)) or 0


def card_ids_in_set(session: Session, set_code: str) -> list[str]:
    """Ids of the locally stored cards of a set."""
    return list(session.scalars(select(Card.id).where(Card.set_code == set_code)))


def cards_in_set_with_quantities(
    session: Session, set_code: str, *, owner: int | None
) -> list[tuple[Card, int, int]]:
    """Cards of a set with their pool quantities ``(card, non-foil, foil)``."""
    rows = session.execute(
        select(Card, _qty(False), _qty(True))
        .outerjoin(CollectionEntry, (CollectionEntry.card_id == Card.id) & pool_of(owner))
        .where(Card.set_code == set_code)
        .group_by(Card.id)
    ).all()
    return [(card, int(regular), int(foil)) for card, regular, foil in rows]


def cards_by_ids(session: Session, card_ids: Sequence[str]) -> dict[str, Card]:
    """Cards by id (unknown ids are left out)."""
    if not card_ids:
        return {}
    return {c.id: c for c in session.scalars(select(Card).where(Card.id.in_(card_ids)))}


def twin_prices(session: Session, normalized_name: str) -> list[Any]:
    """Prices of the cards named ``normalized_name`` that have prices, best match first."""
    return list(
        session.scalars(
            select(Card.prices)
            .where(Card.name == normalized_name, Card.prices.is_not(None), Card.prices != "")
            .order_by(*_PRINTING_ORDER)
        )
    )


def other_printings(session: Session, name: str, card_id: str) -> list[tuple[Any, ...]]:
    """Other printings of a card name with their set name and release date, newest first."""
    return _rows(
        session.execute(
            select(Card, CardSet.name.label("set_name"), CardSet.released_at)
            .join(CardSet, Card.set_code == CardSet.code)
            .where(Card.name == name, Card.id != card_id)
            .order_by(CardSet.released_at.desc())
        )
    )


def card_names_starting_with(session: Session, prefix: str, limit: int) -> list[str]:
    """Distinct card names that start with ``prefix`` (case-insensitive), alphabetical."""
    escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return list(
        session.scalars(
            select(Card.name)
            .where(Card.name.ilike(f"{escaped}%", escape="\\"))
            .distinct()
            .order_by(Card.name)
            .limit(limit)
        )
    )


def best_printing_by_name(
    session: Session,
    name: str,
    *,
    set_code: str | None = None,
    collector_number: str | None = None,
    ignore_case: bool = False,
) -> Card | None:
    """The best stored printing of a card name, optionally narrowed to a set and number."""
    name_match = func.lower(Card.name) == name.lower() if ignore_case else Card.name == name
    query = select(Card).where(name_match)
    if set_code:
        query = query.where(Card.set_code == set_code)
    if set_code and collector_number:
        query = query.where(Card.collector_number == collector_number)
    return session.scalars(query.order_by(*_PRINTING_ORDER).limit(1)).first()


def count_cards_named(session: Session, name: str) -> int:
    """How many stored printings carry exactly this name."""
    return session.scalar(select(func.count()).where(Card.name == name)) or 0


# --- Ingest (the one write path to ``cards``) ---------------------------------


def stored_prices(session: Session, card_id: str) -> tuple[Any, str | None] | None:
    """``(prices, prices_updated_at)`` of a stored card, or None when it is new."""
    row = session.execute(
        select(Card.prices, Card.prices_updated_at).where(Card.id == card_id)
    ).first()
    return (row[0], row[1]) if row else None


def save_card(session: Session, values: dict[str, Any]) -> Card:
    """Insert the card or update every column of the stored one. The caller commits."""
    card = session.get(Card, values["id"])
    if card is None:
        card = Card(**values)
        session.add(card)
    else:
        for column, value in values.items():
            setattr(card, column, value)
    return card


def save_set(session: Session, values: dict[str, Any]) -> CardSet:
    """Insert the set or update every column of the stored one. The caller commits."""
    card_set = session.get(CardSet, values["id"])
    if card_set is None:
        card_set = CardSet(**values)
        session.add(card_set)
    else:
        for column, value in values.items():
            setattr(card_set, column, value)
    return card_set


def update_prices(
    session: Session, card_id: str, prices: Any, legalities: Any, prices_updated_at: str
) -> None:
    """Replace a stored card's prices and legalities. The caller commits."""
    card = session.get(Card, card_id) if card_id else None
    if card is not None:
        card.prices = prices
        card.legalities = legalities
        card.prices_updated_at = prices_updated_at


# --- Lookups by card name (decks) ----------------------------------------------------

NAME_CHUNK = 500  # names per IN (...) query, well under any database's parameter limit


def _chunks(names: Sequence[str]) -> list[Sequence[str]]:
    return [names[i : i + NAME_CHUNK] for i in range(0, len(names), NAME_CHUNK)]


def names_present(session: Session, names: Sequence[str]) -> set[str]:
    """The names among ``names`` that have at least one stored printing."""
    found: set[str] = set()
    for chunk in _chunks(names):
        found.update(
            n
            for n in session.scalars(select(Card.name).where(Card.name.in_(chunk)).distinct())
            if n
        )
    return found


def best_by_names(session: Session, names: Sequence[str]) -> dict[str, Card]:
    """The best stored printing of each name (one with images, then the newest)."""
    best: dict[str, Card] = {}
    for chunk in _chunks(names):
        for card in session.scalars(
            select(Card).where(Card.name.in_(chunk)).order_by(Card.name, *_PRINTING_ORDER)
        ):
            if card.name and card.name not in best:
                best[card.name] = card
    return best


def first_color_identity_by_name(session: Session, names: Sequence[str]) -> dict[str, Any]:
    """The colour identity of the first stored printing of each name."""
    found: dict[str, Any] = {}
    for chunk in _chunks(names):
        for name, identity in session.execute(
            select(Card.name, Card.color_identity).where(Card.name.in_(chunk)).order_by(Card.id)
        ):
            if name:
                found.setdefault(name, identity)
    return found


def distinct_color_identities(session: Session, names: Sequence[str]) -> list[Any]:
    """Distinct colour identities across the printings of the given names."""
    found: list[Any] = []
    for chunk in _chunks(names):
        found.extend(
            session.scalars(select(Card.color_identity).where(Card.name.in_(chunk)).distinct())
        )
    return found


def legality_rows(session: Session, names: Sequence[str]) -> list[tuple[Any, ...]]:
    """``(name, legalities, color_identity, type_line, oracle_text, rarity, card_faces)``
    of every printing of the names."""
    rows: list[tuple[Any, ...]] = []
    for chunk in _chunks(names):
        rows.extend(
            tuple(row)
            for row in session.execute(
                select(
                    Card.name,
                    Card.legalities,
                    Card.color_identity,
                    Card.type_line,
                    Card.oracle_text,
                    Card.rarity,
                    Card.card_faces,
                )
                .where(Card.name.in_(chunk))
                .order_by(Card.name, Card.id)
            )
        )
    return rows


def stored_format_keys(session: Session) -> set[str]:
    """Every format named in a stored card's legalities or in the legality history."""
    formats: set[str] = set()
    for legalities in session.scalars(select(Card.legalities).distinct()):
        if isinstance(legalities, dict):
            formats.update(str(key).lower() for key in legalities if key)
    for name in session.scalars(
        select(CardLegalityHistory.format_name)
        .where(CardLegalityHistory.format_name.is_not(None), CardLegalityHistory.format_name != "")
        .distinct()
    ):
        formats.add(str(name).lower())
    return formats
