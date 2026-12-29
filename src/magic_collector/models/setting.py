"""The ``settings`` key/value table (display currency, theme)."""

from sqlalchemy.orm import Mapped

from magic_collector import schema
from magic_collector.models.base import Base


class Setting(Base):
    """One stored setting. Per-user rows arrive with ticket 29."""

    __table__ = schema.settings

    key: Mapped[str]
    value: Mapped[str | None]
    owner_id: Mapped[int]
