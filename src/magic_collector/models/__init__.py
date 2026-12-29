"""SQLAlchemy ORM models, one module per table group.

Models map the tables declared in ``schema.py`` (the Alembic target
metadata), so a table has one definition. Tables move here surface by surface
(tickets 16-21).
"""

from magic_collector.models.base import Base
from magic_collector.models.setting import Setting

__all__ = ["Base", "Setting"]
