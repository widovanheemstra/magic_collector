"""Display preferences: currency and theme.

Stored in the ``settings`` table. ``owner`` is ignored until ticket 29.
"""

from sqlalchemy.orm import Session

from magic_collector.repositories import settings as repo
from magic_collector.schemas.requests import Currency, Theme

SUPPORTED_CURRENCIES: tuple[Currency, ...] = ("USD", "EUR")
CURRENCY_SYMBOLS: dict[str, str] = {"USD": "$", "EUR": "€"}
SUPPORTED_THEMES: tuple[Theme, ...] = ("light", "dark", "system")
DEFAULT_CURRENCY: Currency = "USD"
DEFAULT_THEME: Theme = "light"


def get_setting(
    session: Session, key: str, default: str | None = None, *, owner: int | None = None
) -> str | None:
    """Stored value of ``key``, or ``default``."""
    value = repo.get_value(session, key, owner=owner)
    return value if value is not None else default


def set_setting(session: Session, key: str, value: object, *, owner: int | None = None) -> None:
    """Store ``value`` (as text) under ``key`` and commit."""
    repo.set_value(session, key, None if value is None else str(value), owner=owner)
    session.commit()


def get_currency(session: Session, *, cookie: str | None = None, owner: int | None = None) -> str:
    """Display currency: the stored setting, else the legacy cookie, else USD."""
    value = get_setting(session, "currency", owner=owner) or cookie or DEFAULT_CURRENCY
    return value if value in SUPPORTED_CURRENCIES else DEFAULT_CURRENCY


def get_theme(session: Session, *, owner: int | None = None) -> str:
    """Display theme: light, dark or system (default light)."""
    value = get_setting(session, "theme", DEFAULT_THEME, owner=owner)
    return value if value in SUPPORTED_THEMES else DEFAULT_THEME


def save_currency(session: Session, currency: Currency, *, owner: int | None = None) -> None:
    """Persist the display currency."""
    set_setting(session, "currency", currency, owner=owner)


def save_theme(session: Session, theme: Theme, *, owner: int | None = None) -> None:
    """Persist the display theme."""
    set_setting(session, "theme", theme, owner=owner)
