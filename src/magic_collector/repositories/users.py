"""Queries for the ``users`` table. Usernames compare case-insensitively."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from magic_collector.models import User


def get(session: Session, user_id: int) -> User | None:
    """The user with this id, or None."""
    return session.get(User, user_id)


def by_username(session: Session, username: str) -> User | None:
    """The user with this username (any letter case), or None."""
    return session.scalars(
        select(User).where(func.lower(User.username) == username.strip().lower())
    ).first()


def count(session: Session) -> int:
    """How many users exist."""
    return session.scalar(select(func.count()).select_from(User)) or 0


def first(session: Session) -> User | None:
    """The user with the lowest id (the owner of data from before accounts)."""
    return session.scalars(select(User).order_by(User.id)).first()


def create(
    session: Session,
    username: str,
    password_hash: str | None,
    *,
    email: str | None = None,
    is_admin: bool = False,
) -> User:
    """Add a user and flush, so its id is known. The caller commits."""
    user = User(username=username, email=email, password_hash=password_hash, is_admin=is_admin)
    session.add(user)
    session.flush()
    return user


def touch_login(session: Session, user: User) -> None:
    """Record a successful login."""
    user.last_login_at = datetime.now(UTC)
