"""Accounts: password hashing, login checks, sign-up and the built-in local user.

Passwords are hashed with argon2id (``argon2-cffi`` defaults). A failed login
never says whether the username or the password was wrong, and an unknown
username still costs one hash check, so timing does not tell either.
"""

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy.orm import Session

from magic_collector.models import User
from magic_collector.repositories import users
from magic_collector.services import collection
from magic_collector.services.errors import ServiceError

_hasher = PasswordHasher()
# Checked against when the username is unknown, so a miss takes as long as a hit.
_DUMMY_HASH = _hasher.hash("not-a-real-password")

LOGIN_FAILED = "Wrong username or password."


class LoginFailed(ServiceError):
    """Unknown user, wrong password, or a user that cannot log in with a password."""

    def __init__(self) -> None:
        super().__init__(LOGIN_FAILED, 401)


def hash_password(password: str) -> str:
    """An argon2id hash of ``password``."""
    return _hasher.hash(password)


def _verify(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def authenticate(session: Session, username: str, password: str) -> User:
    """The user these credentials belong to; raises ``LoginFailed`` otherwise.

    Upgrades the stored hash when the hasher's parameters changed, and records
    the login time. The caller commits.
    """
    user = users.by_username(session, username)
    if user is None or not user.password_hash:
        _verify(_DUMMY_HASH, password)
        raise LoginFailed()
    if not _verify(user.password_hash, password):
        raise LoginFailed()
    if _hasher.check_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    users.touch_login(session, user)
    return user


def create_user(
    session: Session,
    username: str,
    password: str | None,
    *,
    email: str | None = None,
    is_admin: bool = False,
) -> User:
    """Add an account with its own My Collection. Raises ``ServiceError`` when the name is taken.

    ``password`` None makes an account that cannot log in with a password (the local user).
    """
    username = username.strip()
    if users.by_username(session, username) is not None:
        raise ServiceError(f"The username {username!r} is already taken.", 409)
    user = users.create(
        session,
        username,
        hash_password(password) if password else None,
        email=email,
        is_admin=is_admin,
    )
    _create_own_collection(session, user)
    return user


def _create_own_collection(session: Session, user: User) -> None:
    """Every new account starts with its own, empty My Collection (ticket 29)."""
    collection.ensure_default_group(session, owner=user.id)


def change_password(session: Session, user: User, current: str, new: str) -> None:
    """Replace the password after checking the current one. The caller commits."""
    if not user.password_hash or not _verify(user.password_hash, current):
        raise ServiceError("The current password is wrong.", 400)
    user.password_hash = hash_password(new)


def set_password(session: Session, username: str, new: str) -> User:
    """Set a password without the old one (the ``set-password`` command)."""
    user = users.by_username(session, username)
    if user is None:
        raise ServiceError(f"There is no user {username!r}.", 404)
    user.password_hash = hash_password(new)
    return user


def local_user(session: Session, username: str) -> User:
    """The built-in user of local single-user mode, created (without a password) on first use."""
    user = users.by_username(session, username)
    if user is None:
        user = create_user(session, username, None, is_admin=True)
        session.commit()
    return user
