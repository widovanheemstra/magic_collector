"""Queries for decks. Only what the collection surface needs; ticket 20 moves the rest."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from magic_collector.models import Deck, DeckCard


def create_deck(
    session: Session,
    *,
    name: str,
    description: str | None,
    image_url: str | None,
    image_card_id: str | None,
    cards: Sequence[tuple[str, int]],
    owner: int | None = None,
) -> int:
    """Create a deck with its main-deck rows and return its id. The caller commits."""
    deck = Deck(
        name=name,
        description=description,
        format=None,
        image_url=image_url,
        image_card_id=image_card_id,
    )
    session.add(deck)
    session.flush()
    session.add_all(
        DeckCard(deck_id=deck.id, card_name=card_name, quantity=quantity, is_sideboard=False)
        for card_name, quantity in cards
    )
    return deck.id


def count_decks(session: Session, *, owner: int | None = None) -> int:
    """Number of saved decks."""
    return session.scalar(select(func.count()).select_from(Deck)) or 0
