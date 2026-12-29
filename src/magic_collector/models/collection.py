"""Ownership: the collection pool, binders and their members (ADR 0001)."""

from datetime import datetime

from sqlalchemy.orm import Mapped

from magic_collector import schema
from magic_collector.models.base import Base


class CollectionEntry(Base):
    """Copies owned of one printing in one finish (``user_collection`` table)."""

    __table__ = schema.user_collection

    id: Mapped[int]
    card_id: Mapped[str | None]
    quantity: Mapped[int | None]
    is_foil: Mapped[bool | None]
    added_at: Mapped[datetime | None]
    updated_at: Mapped[datetime | None]
    owner_id: Mapped[int]


class CollectionGroup(Base):
    """A binder, or the default "My Collection" pool (``collection_groups`` table)."""

    __table__ = schema.collection_groups

    id: Mapped[int]
    name: Mapped[str]
    image_url: Mapped[str | None]
    image_card_id: Mapped[str | None]
    set_code: Mapped[str | None]
    created_at: Mapped[datetime | None]
    updated_at: Mapped[datetime | None]
    owner_id: Mapped[int]


class BinderCard(Base):
    """A hand-picked member of a binder (``binder_cards`` table)."""

    __table__ = schema.binder_cards

    id: Mapped[int]
    group_id: Mapped[int]
    card_id: Mapped[str]
    added_at: Mapped[datetime | None]
