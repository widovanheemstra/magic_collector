"""Declarative base shared by every model; it uses the Alembic metadata."""

from sqlalchemy.orm import DeclarativeBase

from magic_collector.schema import metadata


class Base(DeclarativeBase):
    """Base class of all ORM models."""

    metadata = metadata
