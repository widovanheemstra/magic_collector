"""Queries for ownership: the pool (``user_collection``), binders and their members.

Every function takes ``owner`` (ignored until ticket 29, decision D21). No
SQLite-specific SQL (decision D10).
"""

from collections.abc import Sequence
from typing import Any, NamedTuple

from sqlalchemy import ColumnElement, Result, case, delete, func, select, update
from sqlalchemy.orm import Session

from magic_collector.models import (
    BinderCard,
    Card,
    CardSet,
    CollectionEntry,
    CollectionGroup,
    Deck,
    DeckCard,
)

DEFAULT_GROUP_NAME = "My Collection"


def _rows(result: Result[Any]) -> list[tuple[Any, ...]]:
    return [tuple(row) for row in result]


def _qty(is_foil: bool) -> ColumnElement[int]:
    return func.coalesce(
        func.sum(case((CollectionEntry.is_foil.is_(is_foil), CollectionEntry.quantity), else_=0)),
        0,
    )


# --- Groups -------------------------------------------------------------------


def default_group_id(session: Session, *, owner: int | None = None) -> int | None:
    """Id of "My Collection", the pool's group (created by the baseline migration)."""
    return session.scalar(
        select(CollectionGroup.id).where(
            CollectionGroup.set_code.is_(None), CollectionGroup.name == DEFAULT_GROUP_NAME
        )
    )


def get_group(
    session: Session, group_id: int, *, owner: int | None = None
) -> CollectionGroup | None:
    """The group with this id, or None."""
    return session.get(CollectionGroup, group_id)


def is_custom_binder(session: Session, group_id: int | None, *, owner: int | None = None) -> bool:
    """True when ``group_id`` is a custom binder (not My Collection, not a set group)."""
    if group_id is None:
        return False
    default_id = default_group_id(session, owner=owner)
    if default_id is None or group_id == default_id:
        return False
    return (
        session.scalar(
            select(CollectionGroup.id).where(
                CollectionGroup.id == group_id, CollectionGroup.set_code.is_(None)
            )
        )
        is not None
    )


def touch_group(session: Session, group_id: int | None, *, owner: int | None = None) -> None:
    """Stamp a group as changed now (``None`` means My Collection)."""
    if group_id is None:
        group_id = default_group_id(session, owner=owner)
    if group_id is not None:
        session.execute(
            update(CollectionGroup)
            .where(CollectionGroup.id == group_id)
            .values(updated_at=func.current_timestamp())
        )


def touch_all_groups(session: Session, *, owner: int | None = None) -> None:
    """Stamp every group as changed now."""
    session.execute(update(CollectionGroup).values(updated_at=func.current_timestamp()))


def create_group(session: Session, name: str, *, owner: int | None = None) -> int:
    """Create a custom binder and return its id."""
    group = CollectionGroup(name=name)
    session.add(group)
    session.flush()
    return group.id


def rename_group(session: Session, group_id: int, name: str, *, owner: int | None = None) -> None:
    """Rename a group and stamp it as changed."""
    session.execute(
        update(CollectionGroup)
        .where(CollectionGroup.id == group_id)
        .values(name=name, updated_at=func.current_timestamp())
    )


def set_group_image(
    session: Session,
    group_id: int,
    image_url: str | None,
    image_card_id: str | None,
    *,
    owner: int | None = None,
) -> None:
    """Store a binder's tile image and the card it came from."""
    session.execute(
        update(CollectionGroup)
        .where(CollectionGroup.id == group_id)
        .values(image_url=image_url, image_card_id=image_card_id)
    )


def delete_group(session: Session, group_id: int, *, owner: int | None = None) -> None:
    """Delete a binder and its membership rows. Pool quantities are untouched."""
    session.execute(delete(BinderCard).where(BinderCard.group_id == group_id))
    session.execute(delete(CollectionGroup).where(CollectionGroup.id == group_id))


def find_custom_group_by_name(
    session: Session, name: str, *, owner: int | None = None
) -> CollectionGroup | None:
    """The custom binder with this exact name, or None."""
    return session.scalar(
        select(CollectionGroup).where(
            CollectionGroup.set_code.is_(None), CollectionGroup.name == name
        )
    )


def list_binders(
    session: Session, *, recent_first: bool = False, owner: int | None = None
) -> list[tuple[Any, ...]]:
    """Every non-set group ``(id, name, image_url, image_card_id, image_artist)``.

    Ordered by name (case-insensitive), or by last change when ``recent_first``.
    """
    artist = (
        select(Card.artist)
        .where(Card.id == CollectionGroup.image_card_id)
        .correlate(CollectionGroup)
        .scalar_subquery()
    )
    query = select(
        CollectionGroup.id,
        CollectionGroup.name,
        CollectionGroup.image_url,
        CollectionGroup.image_card_id,
        artist.label("image_artist"),
    ).where(CollectionGroup.set_code.is_(None))
    if recent_first:
        query = query.order_by(CollectionGroup.updated_at.desc())
    else:
        query = query.order_by(func.lower(CollectionGroup.name))
    return _rows(session.execute(query))


class GroupHeader(NamedTuple):
    """The facts the binder page header needs."""

    id: int
    name: str
    image_url: str | None
    set_code: str | None
    icon_svg_uri: str | None
    image_card_id: str | None
    image_artist: str | None


def group_header(
    session: Session, group_id: int, *, owner: int | None = None
) -> GroupHeader | None:
    """Header data of a group (with its set icon and tile-image artist), or None."""
    artist = (
        select(Card.artist)
        .where(Card.id == CollectionGroup.image_card_id)
        .correlate(CollectionGroup)
        .scalar_subquery()
    )
    row = session.execute(
        select(
            CollectionGroup.id,
            CollectionGroup.name,
            CollectionGroup.image_url,
            CollectionGroup.set_code,
            CardSet.icon_svg_uri,
            CollectionGroup.image_card_id,
            artist.label("image_artist"),
        )
        .outerjoin(CardSet, CardSet.code == CollectionGroup.set_code)
        .where(CollectionGroup.id == group_id)
    ).first()
    return GroupHeader(*row) if row else None


def binder_choices(session: Session, *, owner: int | None = None) -> list[tuple[Any, ...]]:
    """Every non-set group ``(id, name)``, My Collection first, then by name."""
    return _rows(
        session.execute(
            select(CollectionGroup.id, CollectionGroup.name)
            .where(CollectionGroup.set_code.is_(None))
            .order_by(
                case((CollectionGroup.name == DEFAULT_GROUP_NAME, 0), else_=1),
                func.lower(CollectionGroup.name),
            )
        )
    )


# --- Membership ---------------------------------------------------------------


def is_member(session: Session, group_id: int, card_id: str) -> bool:
    """True when the card is a member of the binder."""
    return (
        session.scalar(
            select(BinderCard.id).where(
                BinderCard.group_id == group_id, BinderCard.card_id == card_id
            )
        )
        is not None
    )


def add_membership(session: Session, group_id: int, card_id: str) -> None:
    """Record that a card belongs to a binder (once). Ownership stays in the pool."""
    if not is_member(session, group_id, card_id):
        session.add(BinderCard(group_id=group_id, card_id=card_id))
        session.flush()


def remove_membership(session: Session, group_id: int, card_id: str) -> None:
    """Remove a card from a binder without touching the pool."""
    session.execute(
        delete(BinderCard).where(BinderCard.group_id == group_id, BinderCard.card_id == card_id)
    )


def binder_ids_of_card(session: Session, card_id: str) -> list[int]:
    """Ids of the binders that hold a card."""
    return list(
        session.scalars(select(BinderCard.group_id).where(BinderCard.card_id == card_id).distinct())
    )


def binders_with_membership(
    session: Session, card_id: str, *, owner: int | None = None
) -> list[tuple[int, str, bool]]:
    """Custom binders other than My Collection as ``(id, name, card is a member)``."""
    default_id = default_group_id(session, owner=owner)
    member = (
        select(BinderCard.id)
        .where(BinderCard.group_id == CollectionGroup.id, BinderCard.card_id == card_id)
        .correlate(CollectionGroup)
        .exists()
    )
    rows = session.execute(
        select(CollectionGroup.id, CollectionGroup.name, member)
        .where(CollectionGroup.set_code.is_(None), CollectionGroup.id != default_id)
        .order_by(func.lower(CollectionGroup.name))
    ).all()
    return [(g_id, name, bool(is_in)) for g_id, name, is_in in rows]


def clear_pool(session: Session, *, owner: int | None = None) -> int:
    """Delete every owned copy and every binder membership; returns the entry count removed."""
    count = session.scalar(select(func.count()).select_from(CollectionEntry)) or 0
    session.execute(delete(CollectionEntry))
    session.execute(delete(BinderCard))
    touch_all_groups(session, owner=owner)
    return count


# --- The pool -----------------------------------------------------------------


def get_entry(
    session: Session, card_id: str, is_foil: bool, *, owner: int | None = None
) -> CollectionEntry | None:
    """The pool row of a card in one finish, or None."""
    return session.scalar(
        select(CollectionEntry).where(
            CollectionEntry.card_id == card_id, CollectionEntry.is_foil.is_(is_foil)
        )
    )


def add_entry(
    session: Session, card_id: str, quantity: int, is_foil: bool, *, owner: int | None = None
) -> CollectionEntry:
    """Insert a new pool row."""
    entry = CollectionEntry(card_id=card_id, quantity=quantity, is_foil=is_foil)
    session.add(entry)
    session.flush()
    return entry


def delete_entry(
    session: Session, card_id: str, is_foil: bool, *, owner: int | None = None
) -> None:
    """Delete the pool row of a card in one finish."""
    session.execute(
        delete(CollectionEntry).where(
            CollectionEntry.card_id == card_id, CollectionEntry.is_foil.is_(is_foil)
        )
    )


def delete_card_entries(session: Session, card_id: str, *, owner: int | None = None) -> None:
    """Delete every pool row of a card and its binder membership."""
    session.execute(delete(CollectionEntry).where(CollectionEntry.card_id == card_id))
    session.execute(delete(BinderCard).where(BinderCard.card_id == card_id))


def has_entries(session: Session, card_id: str, *, owner: int | None = None) -> bool:
    """True when any finish of the card is still owned."""
    return (
        session.scalar(
            select(CollectionEntry.id).where(CollectionEntry.card_id == card_id).limit(1)
        )
        is not None
    )


def card_quantities(session: Session, card_id: str, *, owner: int | None = None) -> tuple[int, int]:
    """Pool quantities of a card as ``(non-foil, foil)``."""
    rows = session.execute(
        select(CollectionEntry.is_foil, CollectionEntry.quantity).where(
            CollectionEntry.card_id == card_id
        )
    ).all()
    non_foil = foil = 0
    for is_foil, quantity in rows:
        if is_foil:
            foil = quantity or 0
        else:
            non_foil = quantity or 0
    return non_foil, foil


def owned_card_ids(
    session: Session, card_ids: Sequence[str], *, owner: int | None = None
) -> set[str]:
    """The ids among ``card_ids`` that are owned in either finish."""
    if not card_ids:
        return set()
    rows = session.scalars(
        select(CollectionEntry.card_id)
        .where(CollectionEntry.card_id.in_(card_ids))
        .group_by(CollectionEntry.card_id)
        .having(func.sum(CollectionEntry.quantity) > 0)
    )
    return {card_id for card_id in rows if card_id}


def pool_totals(session: Session, *, owner: int | None = None) -> tuple[int, int, int]:
    """``(copies owned, unique printings owned, unique card names owned)``."""
    copies = session.scalar(select(func.coalesce(func.sum(CollectionEntry.quantity), 0)))
    printings = session.scalar(select(func.count(func.distinct(CollectionEntry.card_id))))
    names = session.scalar(
        select(func.count(func.distinct(Card.name))).join(
            CollectionEntry, CollectionEntry.card_id == Card.id
        )
    )
    return int(copies or 0), int(printings or 0), int(names or 0)


def binder_stats(session: Session, group_id: int, *, owner: int | None = None) -> tuple[int, int]:
    """Copy total and unique-card count of a binder's members, from the pool."""
    row = session.execute(
        select(
            func.coalesce(func.sum(CollectionEntry.quantity), 0),
            func.count(func.distinct(BinderCard.card_id)),
        )
        .select_from(BinderCard)
        .join(CollectionEntry, CollectionEntry.card_id == BinderCard.card_id)
        .where(BinderCard.group_id == group_id)
    ).one()
    return int(row[0]), int(row[1])


def pool_value_rows(
    session: Session, *, set_code: str | None = None, owner: int | None = None
) -> list[tuple[Any, ...]]:
    """``(name, prices, quantity, is_foil)`` for every pool row (optionally of one set)."""
    query = select(Card.name, Card.prices, CollectionEntry.quantity, CollectionEntry.is_foil).join(
        Card, Card.id == CollectionEntry.card_id
    )
    if set_code is not None:
        query = query.where(Card.set_code == set_code)
    return _rows(session.execute(query))


def binder_value_rows(
    session: Session, group_id: int, *, owner: int | None = None
) -> list[tuple[Any, ...]]:
    """``(name, prices, quantity, is_foil)`` for the pool rows of a binder's members."""
    return _rows(
        session.execute(
            select(Card.name, Card.prices, CollectionEntry.quantity, CollectionEntry.is_foil)
            .select_from(BinderCard)
            .join(CollectionEntry, CollectionEntry.card_id == BinderCard.card_id)
            .join(Card, Card.id == CollectionEntry.card_id)
            .where(BinderCard.group_id == group_id)
        )
    )


def pool_cards(session: Session, *, owner: int | None = None) -> list[tuple[Card, int, int]]:
    """Owned cards with their quantities ``(card, non-foil, foil)``, by name then number."""
    rows = session.execute(
        select(Card, _qty(False), _qty(True))
        .join(CollectionEntry, CollectionEntry.card_id == Card.id)
        .group_by(Card.id)
        .order_by(Card.name, Card.collector_number)
    ).all()
    return [(card, int(regular), int(foil)) for card, regular, foil in rows]


def binder_member_cards(
    session: Session, group_id: int, *, owner: int | None = None
) -> list[tuple[Card, int, int]]:
    """A binder's owned member cards with their pool quantities ``(card, non-foil, foil)``."""
    rows = session.execute(
        select(Card, _qty(False), _qty(True))
        .select_from(BinderCard)
        .join(CollectionEntry, CollectionEntry.card_id == BinderCard.card_id)
        .join(Card, Card.id == CollectionEntry.card_id)
        .where(BinderCard.group_id == group_id)
        .group_by(Card.id)
    ).all()
    return [(card, int(regular), int(foil)) for card, regular, foil in rows]


def recent_pool_cards(session: Session, limit: int, *, owner: int | None = None) -> list[Card]:
    """The cards most recently added to or changed in the pool."""
    return list(
        session.scalars(
            select(Card)
            .join(CollectionEntry, CollectionEntry.card_id == Card.id)
            .order_by(CollectionEntry.updated_at.desc(), CollectionEntry.id.desc())
            .limit(limit)
        )
    )


def sets_covered(session: Session, *, owner: int | None = None) -> list[tuple[Any, ...]]:
    """Per owned set ``(code, name, icon, released_at, card_count, unique, copies)``, most copies first."""
    copies = func.coalesce(func.sum(CollectionEntry.quantity), 0).label("owned_qty")
    return _rows(
        session.execute(
            select(
                Card.set_code,
                CardSet.name,
                CardSet.icon_svg_uri,
                CardSet.released_at,
                CardSet.card_count,
                func.count(func.distinct(Card.id)).label("owned_unique"),
                copies,
            )
            .select_from(CollectionEntry)
            .join(Card, Card.id == CollectionEntry.card_id)
            .join(CardSet, CardSet.code == Card.set_code)
            .group_by(Card.set_code)
            .order_by(copies.desc())
        )
    )


def price_refresh_candidates(
    session: Session, *, owner: int | None = None
) -> list[tuple[Any, ...]]:
    """Distinct owned card ids with the time their prices were last refreshed."""
    return _rows(
        session.execute(
            select(CollectionEntry.card_id, Card.prices_updated_at)
            .outerjoin(Card, Card.id == CollectionEntry.card_id)
            .distinct()
        )
    )


def card_names(session: Session, card_ids: Sequence[str]) -> dict[str, str | None]:
    """Display names of cards by id."""
    if not card_ids:
        return {}
    rows = session.execute(select(Card.id, Card.name).where(Card.id.in_(card_ids)))
    return {card_id: name for card_id, name in rows}


# --- Decks that use a card ----------------------------------------------------


def deck_usage(session: Session, card_name: str) -> list[tuple[Any, ...]]:
    """``(deck id, deck name, is_sideboard, copies)`` for the decks that list a card name."""
    return _rows(
        session.execute(
            select(
                Deck.id,
                Deck.name,
                DeckCard.is_sideboard,
                func.coalesce(func.sum(DeckCard.quantity), 0),
            )
            .join(Deck, Deck.id == DeckCard.deck_id)
            .where(DeckCard.card_name == card_name)
            .group_by(Deck.id, DeckCard.is_sideboard)
        )
    )


def owned_by_name(session: Session, card_name: str, *, owner: int | None = None) -> int:
    """Copies owned of a card name across printings and finishes."""
    return int(
        session.scalar(
            select(func.coalesce(func.sum(CollectionEntry.quantity), 0))
            .join(Card, Card.id == CollectionEntry.card_id)
            .where(Card.name == card_name)
        )
        or 0
    )


def deck_card_rows(
    session: Session, group_id: int | None, *, owner: int | None = None
) -> list[tuple[Any, ...]]:
    """``(name, copies, image_uris)`` of a binder's cards (the pool when ``group_id`` is None)."""
    query = select(
        Card.name, func.sum(CollectionEntry.quantity), func.max(Card.image_uris)
    ).select_from(CollectionEntry)
    if group_id is not None:
        query = query.join(BinderCard, BinderCard.card_id == CollectionEntry.card_id).where(
            BinderCard.group_id == group_id
        )
    query = query.join(Card, Card.id == CollectionEntry.card_id).group_by(Card.name)
    return _rows(session.execute(query))


def owned_by_names(
    session: Session, names: Sequence[str] | None = None, *, owner: int | None = None
) -> dict[str, int]:
    """Copies owned per card name across printings and finishes (all names when None)."""
    query = (
        select(Card.name, func.coalesce(func.sum(CollectionEntry.quantity), 0))
        .join(Card, Card.id == CollectionEntry.card_id)
        .group_by(Card.name)
    )
    if names is None:
        return {name: int(total) for name, total in session.execute(query) if name}
    owned: dict[str, int] = {}
    for start in range(0, len(names), 500):
        chunk = names[start : start + 500]
        owned.update(
            {
                name: int(total)
                for name, total in session.execute(query.where(Card.name.in_(chunk)))
                if name
            }
        )
    return owned
