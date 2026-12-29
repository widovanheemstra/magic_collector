"""Queries for the ``settings`` table and the database-wide counts.

Settings are per user, keyed by ``(owner_id, key)`` (ticket 29, decision D21).
An anonymous visitor (``owner=None``) has no stored settings. No SQLite-specific
SQL (decision D10).
"""

from sqlalchemy import Table, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from magic_collector import schema
from magic_collector.models import Setting


def get_value(session: Session, key: str, *, owner: int | None) -> str | None:
    """The owner's value of ``key``, or None when unset (or the table does not exist yet)."""
    if owner is None:
        return None
    try:
        return session.scalar(
            select(Setting.value).where(Setting.key == key, Setting.owner_id == owner)
        )
    except OperationalError:
        # Pre-migration database: treat every setting as unset.
        session.rollback()
        return None


def set_value(session: Session, key: str, value: str | None, *, owner: int) -> None:
    """Insert or update the owner's ``key``. The caller commits."""
    row = session.get(Setting, (owner, key))
    if row is None:
        session.add(Setting(key=key, value=value, owner_id=owner))
    else:
        row.value = value


def _count(session: Session, table: Table) -> int:
    return session.scalar(select(func.count()).select_from(table)) or 0


def database_counts(session: Session, *, owner: int | None) -> dict[str, int]:
    """Counts for the settings page: catalog cards and sets, and the owner's copies and decks."""
    pool = schema.user_collection.c
    copies = session.scalar(
        select(func.coalesce(func.sum(pool.quantity), 0)).where(pool.owner_id == owner)
    )
    decks = session.scalar(
        select(func.count()).select_from(schema.decks).where(schema.decks.c.owner_id == owner)
    )
    return {
        "total_cards": _count(session, schema.cards),
        "total_sets": _count(session, schema.sets),
        "collection_cards": int(copies or 0),
        "total_decks": int(decks or 0),
    }
