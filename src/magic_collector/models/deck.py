"""Decks and their card rows (the deck surface itself moves in ticket 20)."""

from datetime import datetime

from sqlalchemy.orm import Mapped

from magic_collector import schema
from magic_collector.models.base import Base


class Deck(Base):
    """A saved deck (``decks`` table)."""

    __table__ = schema.decks

    id: Mapped[int]
    name: Mapped[str]
    description: Mapped[str | None]
    format: Mapped[str | None]
    created_at: Mapped[datetime | None]
    updated_at: Mapped[datetime | None]
    image_url: Mapped[str | None]
    image_card_id: Mapped[str | None]
    owner_id: Mapped[int]


class DeckCard(Base):
    """One card name with a quantity in a deck (``deck_cards`` table)."""

    __table__ = schema.deck_cards

    id: Mapped[int]
    deck_id: Mapped[int | None]
    card_name: Mapped[str]
    quantity: Mapped[int]
    is_sideboard: Mapped[bool | None]
    created_at: Mapped[datetime | None]
    is_commander: Mapped[bool]
