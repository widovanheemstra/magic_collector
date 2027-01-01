"""Queries for decks and their card rows.

Every query is scoped to ``owner`` (ticket 29, decision D21): decks through
``owner_id``, card rows through their deck. ``owner=None`` is an anonymous
visitor, who has no decks. Writes need a real owner. No SQLite-specific SQL
(decision D10).
"""

from collections.abc import Collection, Sequence
from typing import Any

from sqlalchemy import ColumnElement, Select, delete, func, select, update
from sqlalchemy.orm import Session

from magic_collector.domain.card_images import card_id_from_image_url
from magic_collector.models import Card, Deck, DeckCard
from magic_collector.repositories.ownership import decks_of


def _artist() -> Any:
    return (
        select(Card.artist)
        .where(Card.id == Deck.image_card_id)
        .correlate(Deck)
        .scalar_subquery()
        .label("image_artist")
    )


_mine = decks_of


def _my_deck_ids(owner: int | None) -> Select[int]:
    return select(Deck.id).where(_mine(owner))


def _rows_of(deck_id: int, owner: int | None) -> ColumnElement[bool]:
    """Card rows of one deck, only when the owner owns it."""
    return (DeckCard.deck_id == deck_id) & DeckCard.deck_id.in_(_my_deck_ids(owner))


def get_deck(session: Session, deck_id: int, *, owner: int | None) -> Deck | None:
    """The owner's deck with this id, or None (also when it belongs to someone else)."""
    return session.scalar(select(Deck).where(Deck.id == deck_id, _mine(owner)))


def _cover_card_name() -> Any:
    return (
        select(Card.name)
        .where(Card.id == Deck.image_card_id)
        .correlate(Deck)
        .scalar_subquery()
        .label("image_card_name")
    )


def deck_with_cover_card(
    session: Session, deck_id: int, *, owner: int | None
) -> tuple[Deck, str | None, str | None] | None:
    """A deck with the artist and name of its cover card, or None when the deck does not exist."""
    row = session.execute(
        select(Deck, _artist(), _cover_card_name()).where(Deck.id == deck_id, _mine(owner))
    ).first()
    return (row[0], row[1], row[2]) if row else None


def list_decks(session: Session, *, owner: int | None) -> list[tuple[Deck, str | None]]:
    """Every deck with its cover artist, most recently changed first."""
    rows = session.execute(
        select(Deck, _artist()).where(_mine(owner)).order_by(Deck.updated_at.desc(), Deck.id.desc())
    )
    return [(deck, artist) for deck, artist in rows]


def list_deck_names(session: Session, *, owner: int | None) -> list[tuple[int, str]]:
    """``(id, name)`` of every deck, by name (case-insensitive)."""
    rows = session.execute(
        select(Deck.id, Deck.name).where(_mine(owner)).order_by(func.lower(Deck.name))
    )
    return [(deck_id, name) for deck_id, name in rows]


def count_decks(session: Session, *, owner: int | None) -> int:
    """Number of saved decks."""
    return session.scalar(select(func.count()).select_from(Deck).where(_mine(owner))) or 0


def create_deck(
    session: Session,
    *,
    name: str,
    description: str | None = None,
    format_name: str | None = None,
    image_url: str | None = None,
    image_card_id: str | None = None,
    cards: Sequence[tuple[str, int]] = (),
    owner: int,
) -> int:
    """Create a deck with main-deck rows and return its id. The caller commits."""
    deck = Deck(
        name=name,
        description=description,
        format=format_name,
        image_url=image_url,
        image_card_id=image_card_id,
        owner_id=owner,
    )
    session.add(deck)
    session.flush()
    add_cards(
        session,
        deck.id,
        [(card_name, quantity, False) for card_name, quantity in cards],
        owner=owner,
    )
    return deck.id


def update_deck(
    session: Session,
    deck_id: int,
    *,
    name: str,
    description: str | None,
    format_name: str | None,
    owner: int | None,
) -> None:
    """Change a deck's header fields and stamp it as changed."""
    session.execute(
        update(Deck)
        .where(Deck.id == deck_id, _mine(owner))
        .values(
            name=name,
            description=description,
            format=format_name,
            updated_at=func.current_timestamp(),
        )
    )


def rename_deck(session: Session, deck_id: int, name: str, *, owner: int | None) -> None:
    """Rename a deck and stamp it as changed."""
    session.execute(
        update(Deck)
        .where(Deck.id == deck_id, _mine(owner))
        .values(name=name, updated_at=func.current_timestamp())
    )


def touch_deck(session: Session, deck_id: int, *, owner: int | None) -> None:
    """Stamp a deck as changed now."""
    session.execute(
        update(Deck)
        .where(Deck.id == deck_id, _mine(owner))
        .values(updated_at=func.current_timestamp())
    )


def set_deck_image(
    session: Session,
    deck_id: int,
    image_url: str | None,
    image_card_id: str | None,
    *,
    owner: int | None,
) -> None:
    """Store a deck's cover image and the card it came from."""
    session.execute(
        update(Deck)
        .where(Deck.id == deck_id, _mine(owner))
        .values(image_url=image_url, image_card_id=image_card_id)
    )


def set_cover_from_url(
    session: Session, deck_id: int, image_url: str | None, *, owner: int | None
) -> None:
    """Use an image URL as the deck cover; a Scryfall image also records its card."""
    set_deck_image(session, deck_id, image_url, card_id_from_image_url(image_url), owner=owner)


def delete_deck(session: Session, deck_id: int, *, owner: int | None) -> None:
    """Delete one of the owner's decks and its card rows."""
    session.execute(delete(DeckCard).where(_rows_of(deck_id, owner)))
    session.execute(delete(Deck).where(Deck.id == deck_id, _mine(owner)))


def deck_image_urls(session: Session, *, owner: int | None) -> list[str | None]:
    """The cover image URL of each of the owner's decks."""
    return list(session.scalars(select(Deck.image_url).where(_mine(owner))))


def delete_all_decks(session: Session, *, owner: int | None) -> int:
    """Delete every deck of the owner and its card rows; returns how many were deleted."""
    count = count_decks(session, owner=owner)
    session.execute(delete(DeckCard).where(DeckCard.deck_id.in_(_my_deck_ids(owner))))
    session.execute(delete(Deck).where(_mine(owner)))
    return count


# --- Card rows ------------------------------------------------------------------------


def add_cards(
    session: Session,
    deck_id: int,
    entries: Sequence[tuple[str, int, bool]],
    *,
    owner: int | None,
    commanders: Collection[str] = (),
) -> None:
    """Insert ``(card name, quantity, is_sideboard)`` rows into one of the owner's decks.

    The main-deck rows of the names in ``commanders`` are marked as the commanders.
    """
    if get_deck(session, deck_id, owner=owner) is None:
        raise LookupError(f"deck {deck_id} is not one of the owner's decks")
    session.add_all(
        DeckCard(
            deck_id=deck_id,
            card_name=name,
            quantity=quantity,
            is_sideboard=is_side,
            is_commander=not is_side and name in commanders,
        )
        for name, quantity, is_side in entries
    )
    session.flush()


def commander_names(session: Session, deck_id: int, *, owner: int | None) -> list[str]:
    """The card names of the deck's commander rows (main deck), in the order they were added."""
    return list(
        session.scalars(
            select(DeckCard.card_name)
            .where(
                _rows_of(deck_id, owner),
                DeckCard.is_commander.is_(True),
                DeckCard.is_sideboard.is_not(True),
            )
            .order_by(DeckCard.id)
        )
    )


def set_commander(
    session: Session, deck_id: int, name: str, is_commander: bool, *, owner: int | None
) -> None:
    """Mark or unmark the deck's main-deck row of a card name as a commander."""
    session.execute(
        update(DeckCard)
        .where(
            _rows_of(deck_id, owner),
            DeckCard.card_name == name,
            DeckCard.is_sideboard.is_not(True),
        )
        .values(is_commander=is_commander)
    )


def clear_cards(session: Session, deck_id: int, *, owner: int | None) -> None:
    """Delete every card row of a deck."""
    session.execute(delete(DeckCard).where(_rows_of(deck_id, owner)))


def get_card_row(
    session: Session, deck_id: int, name: str, is_sideboard: bool, *, owner: int | None
) -> DeckCard | None:
    """The deck's row for a card name in one zone, or None."""
    return session.scalar(
        select(DeckCard).where(
            _rows_of(deck_id, owner),
            DeckCard.card_name == name,
            DeckCard.is_sideboard.is_(is_sideboard),
        )
    )


def delete_card_row(
    session: Session, deck_id: int, name: str, is_sideboard: bool, *, owner: int | None
) -> None:
    """Delete the deck's row for a card name in one zone."""
    session.execute(
        delete(DeckCard).where(
            _rows_of(deck_id, owner),
            DeckCard.card_name == name,
            DeckCard.is_sideboard.is_(is_sideboard),
        )
    )


def card_entries(
    session: Session, deck_id: int, *, owner: int | None
) -> list[tuple[str, int, bool]]:
    """``(card name, quantity, is_sideboard)`` of a deck, main deck first, by name."""
    rows = session.execute(
        select(DeckCard.card_name, DeckCard.quantity, DeckCard.is_sideboard)
        .where(_rows_of(deck_id, owner))
        .order_by(DeckCard.is_sideboard, DeckCard.card_name)
    )
    return [(name, quantity, bool(side)) for name, quantity, side in rows]


def all_card_entries(session: Session, *, owner: int | None) -> list[tuple[int, str, int, bool]]:
    """``(deck id, card name, quantity, is_sideboard)`` of every deck of the owner."""
    rows = session.execute(
        select(DeckCard.deck_id, DeckCard.card_name, DeckCard.quantity, DeckCard.is_sideboard)
        .where(DeckCard.deck_id.in_(_my_deck_ids(owner)))
        .order_by(DeckCard.deck_id, DeckCard.card_name)
    )
    return [
        (deck_id, name, quantity, bool(side))
        for deck_id, name, quantity, side in rows
        if deck_id is not None
    ]


def name_totals(session: Session, deck_id: int, *, owner: int | None) -> list[tuple[str, int]]:
    """``(card name, copies)`` of a deck across main deck and sideboard."""
    rows = session.execute(
        select(DeckCard.card_name, func.sum(DeckCard.quantity))
        .where(_rows_of(deck_id, owner))
        .group_by(DeckCard.card_name)
    )
    return [(name, int(total)) for name, total in rows]
