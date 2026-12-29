"""Database statistics for the settings page."""

from sqlalchemy.orm import Session

from magic_collector.repositories import settings as repo
from magic_collector.schemas.responses import DatabaseStats


def get_database_stats(session: Session, *, owner: int | None = None) -> DatabaseStats:
    """Counts of cards, sets, collection copies and decks."""
    return DatabaseStats(**repo.database_counts(session, owner=owner))
