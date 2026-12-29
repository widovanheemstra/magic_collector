"""Queries for the ``settings`` table and the database-wide counts.

``owner`` is accepted by every function and ignored until ticket 29 adds
``owner_id`` columns (decision D21). No SQLite-specific SQL (decision D10).
"""

from sqlalchemy import Table, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from magic_collector import schema
from magic_collector.models import Setting


def get_value(session: Session, key: str, *, owner: int | None = None) -> str | None:
    """Stored value of ``key``, or None when unset (or the table does not exist yet)."""
    try:
        return session.scalar(select(Setting.value).where(Setting.key == key))
    except OperationalError:
        # Pre-migration database: treat every setting as unset.
        session.rollback()
        return None


def set_value(session: Session, key: str, value: str | None, *, owner: int | None = None) -> None:
    """Insert or update ``key``. The caller commits."""
    row = session.get(Setting, key)
    if row is None:
        session.add(Setting(key=key, value=value))
    else:
        row.value = value


def _count(session: Session, table: Table) -> int:
    return session.scalar(select(func.count()).select_from(table)) or 0


def database_counts(session: Session, *, owner: int | None = None) -> dict[str, int]:
    """Row counts for the settings page: cards, sets, collection copies, decks."""
    copies = session.scalar(select(func.coalesce(func.sum(schema.user_collection.c.quantity), 0)))
    return {
        "total_cards": _count(session, schema.cards),
        "total_sets": _count(session, schema.sets),
        "collection_cards": int(copies or 0),
        "total_decks": _count(session, schema.decks),
    }
