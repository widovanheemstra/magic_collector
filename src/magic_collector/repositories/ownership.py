"""Owner filters shared by the repositories (ticket 29, decision D21).

``owner=None`` is an anonymous visitor, who owns nothing: each filter is then
``false()``, so reads come back empty instead of showing someone else's rows.
"""

from sqlalchemy import ColumnElement, false

from magic_collector.models import CollectionEntry, CollectionGroup, Deck


def pool_of(owner: int | None) -> ColumnElement[bool]:
    """Pool rows (``user_collection``) of ``owner``."""
    return CollectionEntry.owner_id == owner if owner is not None else false()


def groups_of(owner: int | None) -> ColumnElement[bool]:
    """Groups (My Collection, binders, set groups) of ``owner``."""
    return CollectionGroup.owner_id == owner if owner is not None else false()


def decks_of(owner: int | None) -> ColumnElement[bool]:
    """Decks of ``owner``."""
    return Deck.owner_id == owner if owner is not None else false()
