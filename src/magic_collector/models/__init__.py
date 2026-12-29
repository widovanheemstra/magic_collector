"""SQLAlchemy ORM models, one module per table group.

Models map the tables declared in ``schema.py`` (the Alembic target
metadata), so a table has one definition. Tables move here surface by surface
(tickets 16-21).
"""

from magic_collector.models.base import Base
from magic_collector.models.catalog import (
    Card,
    CardKeyword,
    CardLegalityHistory,
    CardPriceHistory,
    CardSet,
)
from magic_collector.models.collection import BinderCard, CollectionEntry, CollectionGroup
from magic_collector.models.deck import Deck, DeckCard
from magic_collector.models.setting import Setting
from magic_collector.models.user import User

__all__ = [
    "BinderCard",
    "Base",
    "Card",
    "CardKeyword",
    "CardLegalityHistory",
    "CardPriceHistory",
    "CardSet",
    "CollectionEntry",
    "CollectionGroup",
    "Deck",
    "DeckCard",
    "Setting",
    "User",
]
