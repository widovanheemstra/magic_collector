"""Binders and decks whose tile image URL starts with a prefix (upload moves)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from magic_collector.models import CollectionGroup, Deck


def binders_with_image_prefix(session: Session, prefix: str) -> list[CollectionGroup]:
    """Every binder whose ``image_url`` starts with ``prefix``."""
    return list(
        session.scalars(select(CollectionGroup).where(CollectionGroup.image_url.startswith(prefix)))
    )


def decks_with_image_prefix(session: Session, prefix: str) -> list[Deck]:
    """Every deck whose ``image_url`` starts with ``prefix``."""
    return list(session.scalars(select(Deck).where(Deck.image_url.startswith(prefix))))
