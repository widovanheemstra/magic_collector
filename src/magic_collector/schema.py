"""SQLAlchemy table definitions: the target metadata for Alembic.

``alembic check`` compares this module with the migrated database, so a table
or column added here needs a migration (and the other way round). The ORM
models in ``models/`` map onto these tables.
"""

import json
from typing import Any

from sqlalchemy import (
    REAL,
    TIMESTAMP,
    Boolean,
    Column,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    Table,
    Text,
    TypeDecorator,
    UniqueConstraint,
    text,
)

metadata = MetaData()


class JsonText(TypeDecorator[Any]):
    """JSON value kept in a TEXT column (decision D10: no SQLite-only JSON functions).

    The ORM reads it as a Python object (dict or list) and writes one as JSON
    text. The column stays ``TEXT`` in the database, so rows written as JSON
    strings by the ingest code and by older versions read back unchanged, and
    no migration is needed. Empty or invalid text reads as ``None``.
    """

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: Any) -> str | None:
        """Serialise a Python value; text is assumed to be JSON already."""
        if value is None or isinstance(value, str):
            return value
        return json.dumps(value)

    def process_result_value(self, value: str | None, dialect: Any) -> Any:
        """Decode stored JSON text, or ``None`` when it is empty or invalid."""
        if not value:
            return None
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return None


_NOW = text("CURRENT_TIMESTAMP")


def _owner() -> Column[int]:
    """The user who owns the row (ticket 29). Added by revision 0005, so it comes last."""
    return Column("owner_id", Integer, ForeignKey("users.id"), nullable=False)


def _created_at(name="created_at"):
    return Column(name, TIMESTAMP, server_default=_NOW)


sets = Table(
    "sets",
    metadata,
    Column("id", Text, primary_key=True, nullable=True),
    Column("code", Text, unique=True),
    Column("name", Text),
    Column("set_type", Text),
    Column("released_at", Text),
    Column("block_code", Text),
    Column("block", Text),
    Column("parent_set_code", Text),
    Column("card_count", Integer),
    Column("digital", Boolean),
    Column("foil_only", Boolean),
    Column("nonfoil_only", Boolean),
    Column("scryfall_uri", Text),
    Column("uri", Text),
    Column("icon_svg_uri", Text),
    Column("search_uri", Text),
    Column("printed_size", Integer),
    _created_at(),
)

cards = Table(
    "cards",
    metadata,
    Column("id", Text, primary_key=True, nullable=True),
    Column("name", Text),
    Column("mana_cost", Text),
    Column("cmc", REAL),
    Column("type_line", Text),
    Column("oracle_text", Text),
    Column("power", Text),
    Column("toughness", Text),
    Column("colors", JsonText),
    Column("color_identity", JsonText),
    Column("legalities", JsonText),
    Column("games", JsonText),
    Column("reserved", Boolean),
    Column("foil", Boolean),
    Column("nonfoil", Boolean),
    Column("finishes", JsonText),
    Column("oversized", Boolean),
    Column("promo", Boolean),
    Column("reprint", Boolean),
    Column("variation", Boolean),
    Column("set_id", Text, ForeignKey("sets.id")),
    Column("set_code", Text),
    Column("set_name", Text),
    Column("collector_number", Text),
    Column("rarity", Text),
    Column("artist", Text),
    Column("border_color", Text),
    Column("frame", Text),
    Column("full_art", Boolean),
    Column("textless", Boolean),
    Column("booster", Boolean),
    Column("story_spotlight", Boolean),
    Column("edhrec_rank", Integer),
    Column("penny_rank", Integer),
    Column("prices", JsonText),
    Column("related_uris", JsonText),
    Column("purchase_uris", JsonText),
    Column("image_uris", JsonText),
    Column("card_faces", JsonText),
    _created_at(),
    Column("prices_updated_at", Text),
    Index("idx_cards_name", "name"),
    Index("idx_cards_set_id", "set_id"),
    Index("idx_cards_set_code", "set_code"),
)

card_keywords = Table(
    "card_keywords",
    metadata,
    Column("card_id", Text, ForeignKey("cards.id"), nullable=False),
    Column("keyword", Text, nullable=False),
    PrimaryKeyConstraint("card_id", "keyword"),
)

card_legalities_history = Table(
    "card_legalities_history",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True, nullable=True),
    Column("card_id", Text, ForeignKey("cards.id")),
    Column("format_name", Text),
    Column("legality_status", Text),
    _created_at("recorded_at"),
    Index("idx_card_legalities_history_card_id", "card_id"),
    sqlite_autoincrement=True,
)

card_prices_history = Table(
    "card_prices_history",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True, nullable=True),
    Column("card_id", Text, ForeignKey("cards.id")),
    Column("price_type", Text),
    Column("price_value", Text),
    Column("currency", Text),
    _created_at("recorded_at"),
    Index("idx_card_prices_history_card_id", "card_id"),
    sqlite_autoincrement=True,
)

user_collection = Table(
    "user_collection",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True, nullable=True),
    Column("card_id", Text, ForeignKey("cards.id")),
    Column("quantity", Integer, server_default=text("1")),
    Column("is_foil", Boolean, server_default=text("FALSE")),
    _created_at("added_at"),
    _created_at("updated_at"),
    _owner(),
    UniqueConstraint("owner_id", "card_id", "is_foil", name="uq_user_collection_owner_card_finish"),
    Index("idx_user_collection_card_id", "card_id"),
    sqlite_autoincrement=True,
)

decks = Table(
    "decks",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True, nullable=True),
    Column("name", Text, nullable=False),
    Column("description", Text),
    Column("format", Text),
    _created_at(),
    _created_at("updated_at"),
    Column("image_url", Text),
    Column("image_card_id", Text),
    _owner(),
    Index("idx_decks_owner_id", "owner_id"),
    sqlite_autoincrement=True,
)

deck_cards = Table(
    "deck_cards",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True, nullable=True),
    Column("deck_id", Integer, ForeignKey("decks.id", ondelete="CASCADE")),
    Column("card_name", Text, nullable=False),
    Column("quantity", Integer, nullable=False, server_default=text("1")),
    Column("is_sideboard", Boolean, server_default=text("FALSE")),
    _created_at(),
    # The deck's commander (at most two main-deck rows; deck-builder-fixes 02).
    Column("is_commander", Boolean, nullable=False, server_default=text("FALSE")),
    Index("idx_deck_cards_deck_id", "deck_id"),
    sqlite_autoincrement=True,
)

collection_groups = Table(
    "collection_groups",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True, nullable=True),
    Column("name", Text, nullable=False),
    Column("image_url", Text),
    Column("image_card_id", Text),
    Column("set_code", Text, ForeignKey("sets.code")),
    _created_at(),
    _created_at("updated_at"),
    _owner(),
    UniqueConstraint("owner_id", "set_code", name="uq_collection_groups_owner_set"),
    sqlite_autoincrement=True,
)

binder_cards = Table(
    "binder_cards",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True, nullable=True),
    Column(
        "group_id", Integer, ForeignKey("collection_groups.id", ondelete="CASCADE"), nullable=False
    ),
    Column("card_id", Text, ForeignKey("cards.id"), nullable=False),
    _created_at("added_at"),
    UniqueConstraint("group_id", "card_id"),
    Index("idx_binder_cards_group_id", "group_id"),
    Index("idx_binder_cards_card_id", "card_id"),
    sqlite_autoincrement=True,
)

settings = Table(
    "settings",
    metadata,
    Column("key", Text, nullable=False),
    Column("value", Text),
    _owner(),
    PrimaryKeyConstraint("owner_id", "key", name="pk_settings"),
)

users = Table(
    "users",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("username", Text, nullable=False),
    Column("email", Text),
    # argon2 hash; NULL means the account cannot log in with a password (the built-in local user).
    Column("password_hash", Text),
    Column("is_admin", Boolean, nullable=False, server_default=text("FALSE")),
    _created_at(),
    Column("last_login_at", TIMESTAMP),
    UniqueConstraint("username", name="uq_users_username"),
    sqlite_autoincrement=True,
)
