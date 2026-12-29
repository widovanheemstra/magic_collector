"""User accounts (``users`` table). Login state lives in ``web/auth.py``."""

from datetime import datetime

from sqlalchemy.orm import Mapped

from magic_collector import schema
from magic_collector.models.base import Base


class User(Base):
    """One account. ``password_hash`` is an argon2 hash, or None for the built-in local user."""

    __table__ = schema.users

    id: Mapped[int]
    username: Mapped[str]
    email: Mapped[str | None]
    password_hash: Mapped[str | None]
    is_admin: Mapped[bool]
    created_at: Mapped[datetime | None]
    last_login_at: Mapped[datetime | None]
