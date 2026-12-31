"""Tile image lookups: who uses an upload, and the binders and decks to move (upload moves).

The prefix lookups cover every user on purpose: ``move-uploads`` is an admin
command that rewrites stored URLs for the whole database. :func:`image_in_use`
does too: a file may only be deleted when no row of any user points at it,
which also protects rows shared between users before uploads became private.
"""

from sqlalchemy import exists, or_, select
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


def owner_uses_image(session: Session, image_url: str, owner: int | None) -> bool:
    """True when one of the owner's binders or decks has this tile image."""
    if owner is None:
        return False
    in_binder = exists().where(
        CollectionGroup.image_url == image_url, CollectionGroup.owner_id == owner
    )
    in_deck = exists().where(Deck.image_url == image_url, Deck.owner_id == owner)
    return bool(session.scalar(select(or_(in_binder, in_deck))))


def image_in_use(session: Session, image_url: str) -> bool:
    """True when any binder or deck, of any user, has this tile image."""
    in_binder = exists().where(CollectionGroup.image_url == image_url)
    in_deck = exists().where(Deck.image_url == image_url)
    return bool(session.scalar(select(or_(in_binder, in_deck))))
