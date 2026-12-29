"""Queries for decks and their card rows.

Every function takes ``owner`` (ignored until ticket 29, decision D21). No
SQLite-specific SQL (decision D10).
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from magic_collector.domain.card_images import card_id_from_image_url
from magic_collector.models import Card, Deck, DeckCard


def _artist() -> Any:
    return (
        select(Card.artist)
        .where(Card.id == Deck.image_card_id)
        .correlate(Deck)
        .scalar_subquery()
        .label("image_artist")
    )


def get_deck(session: Session, deck_id: int, *, owner: int | None = None) -> Deck | None:
    """The deck with this id, or None."""
    return session.get(Deck, deck_id)


def deck_with_artist(
    session: Session, deck_id: int, *, owner: int | None = None
) -> tuple[Deck, str | None] | None:
    """A deck and the artist of its cover card, or None when the deck does not exist."""
    row = session.execute(select(Deck, _artist()).where(Deck.id == deck_id)).first()
    return (row[0], row[1]) if row else None


def list_decks(session: Session, *, owner: int | None = None) -> list[tuple[Deck, str | None]]:
    """Every deck with its cover artist, most recently changed first."""
    rows = session.execute(select(Deck, _artist()).order_by(Deck.updated_at.desc(), Deck.id.desc()))
    return [(deck, artist) for deck, artist in rows]


def list_deck_names(session: Session, *, owner: int | None = None) -> list[tuple[int, str]]:
    """``(id, name)`` of every deck, by name (case-insensitive)."""
    rows = session.execute(select(Deck.id, Deck.name).order_by(func.lower(Deck.name)))
    return [(deck_id, name) for deck_id, name in rows]


def count_decks(session: Session, *, owner: int | None = None) -> int:
    """Number of saved decks."""
    return session.scalar(select(func.count()).select_from(Deck)) or 0


def create_deck(
    session: Session,
    *,
    name: str,
    description: str | None = None,
    format_name: str | None = None,
    image_url: str | None = None,
    image_card_id: str | None = None,
    cards: Sequence[tuple[str, int]] = (),
    owner: int | None = None,
) -> int:
    """Create a deck with main-deck rows and return its id. The caller commits."""
    deck = Deck(
        name=name,
        description=description,
        format=format_name,
        image_url=image_url,
        image_card_id=image_card_id,
    )
    session.add(deck)
    session.flush()
    add_cards(session, deck.id, [(card_name, quantity, False) for card_name, quantity in cards])
    return deck.id


def update_deck(
    session: Session,
    deck_id: int,
    *,
    name: str,
    description: str | None,
    format_name: str | None,
    owner: int | None = None,
) -> None:
    """Change a deck's header fields and stamp it as changed."""
    session.execute(
        update(Deck)
        .where(Deck.id == deck_id)
        .values(
            name=name,
            description=description,
            format=format_name,
            updated_at=func.current_timestamp(),
        )
    )


def rename_deck(session: Session, deck_id: int, name: str, *, owner: int | None = None) -> None:
    """Rename a deck and stamp it as changed."""
    session.execute(
        update(Deck)
        .where(Deck.id == deck_id)
        .values(name=name, updated_at=func.current_timestamp())
    )


def touch_deck(session: Session, deck_id: int, *, owner: int | None = None) -> None:
    """Stamp a deck as changed now."""
    session.execute(
        update(Deck).where(Deck.id == deck_id).values(updated_at=func.current_timestamp())
    )


def set_deck_image(
    session: Session,
    deck_id: int,
    image_url: str | None,
    image_card_id: str | None,
    *,
    owner: int | None = None,
) -> None:
    """Store a deck's cover image and the card it came from."""
    session.execute(
        update(Deck)
        .where(Deck.id == deck_id)
        .values(image_url=image_url, image_card_id=image_card_id)
    )


def set_cover_from_url(
    session: Session, deck_id: int, image_url: str | None, *, owner: int | None = None
) -> None:
    """Use an image URL as the deck cover; a Scryfall image also records its card."""
    set_deck_image(session, deck_id, image_url, card_id_from_image_url(image_url), owner=owner)


def delete_deck(session: Session, deck_id: int, *, owner: int | None = None) -> None:
    """Delete a deck and its card rows."""
    session.execute(delete(DeckCard).where(DeckCard.deck_id == deck_id))
    session.execute(delete(Deck).where(Deck.id == deck_id))


def delete_all_decks(session: Session, *, owner: int | None = None) -> int:
    """Delete every deck and its card rows; returns how many decks were deleted."""
    count = count_decks(session, owner=owner)
    session.execute(delete(DeckCard))
    session.execute(delete(Deck))
    return count


# --- Card rows ------------------------------------------------------------------------


def add_cards(
    session: Session,
    deck_id: int,
    entries: Sequence[tuple[str, int, bool]],
    *,
    owner: int | None = None,
) -> None:
    """Insert ``(card name, quantity, is_sideboard)`` rows."""
    session.add_all(
        DeckCard(deck_id=deck_id, card_name=name, quantity=quantity, is_sideboard=is_side)
        for name, quantity, is_side in entries
    )
    session.flush()


def clear_cards(session: Session, deck_id: int, *, owner: int | None = None) -> None:
    """Delete every card row of a deck."""
    session.execute(delete(DeckCard).where(DeckCard.deck_id == deck_id))


def get_card_row(
    session: Session, deck_id: int, name: str, is_sideboard: bool, *, owner: int | None = None
) -> DeckCard | None:
    """The deck's row for a card name in one zone, or None."""
    return session.scalar(
        select(DeckCard).where(
            DeckCard.deck_id == deck_id,
            DeckCard.card_name == name,
            DeckCard.is_sideboard.is_(is_sideboard),
        )
    )


def delete_card_row(
    session: Session, deck_id: int, name: str, is_sideboard: bool, *, owner: int | None = None
) -> None:
    """Delete the deck's row for a card name in one zone."""
    session.execute(
        delete(DeckCard).where(
            DeckCard.deck_id == deck_id,
            DeckCard.card_name == name,
            DeckCard.is_sideboard.is_(is_sideboard),
        )
    )


def card_entries(
    session: Session, deck_id: int, *, owner: int | None = None
) -> list[tuple[str, int, bool]]:
    """``(card name, quantity, is_sideboard)`` of a deck, main deck first, by name."""
    rows = session.execute(
        select(DeckCard.card_name, DeckCard.quantity, DeckCard.is_sideboard)
        .where(DeckCard.deck_id == deck_id)
        .order_by(DeckCard.is_sideboard, DeckCard.card_name)
    )
    return [(name, quantity, bool(side)) for name, quantity, side in rows]


def all_card_entries(
    session: Session, *, owner: int | None = None
) -> list[tuple[int, str, int, bool]]:
    """``(deck id, card name, quantity, is_sideboard)`` of every deck."""
    rows = session.execute(
        select(DeckCard.deck_id, DeckCard.card_name, DeckCard.quantity, DeckCard.is_sideboard)
        .where(DeckCard.deck_id.is_not(None))
        .order_by(DeckCard.deck_id, DeckCard.card_name)
    )
    return [
        (deck_id, name, quantity, bool(side))
        for deck_id, name, quantity, side in rows
        if deck_id is not None
    ]


def name_totals(
    session: Session, deck_id: int, *, owner: int | None = None
) -> list[tuple[str, int]]:
    """``(card name, copies)`` of a deck across main deck and sideboard."""
    rows = session.execute(
        select(DeckCard.card_name, func.sum(DeckCard.quantity))
        .where(DeckCard.deck_id == deck_id)
        .group_by(DeckCard.card_name)
    )
    return [(name, int(total)) for name, total in rows]


def zone_totals(session: Session, deck_id: int, *, owner: int | None = None) -> tuple[int, int]:
    """Copies in the main deck and in the sideboard."""

    def total(is_side: bool) -> int:
        return int(
            session.scalar(
                select(func.coalesce(func.sum(DeckCard.quantity), 0)).where(
                    DeckCard.deck_id == deck_id, DeckCard.is_sideboard.is_(is_side)
                )
            )
            or 0
        )

    return total(False), total(True)
