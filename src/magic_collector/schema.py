"""SQLAlchemy table definitions: the target metadata for Alembic.

``alembic check`` compares this module with the migrated database, so a table
or column added here needs a migration (and the other way round). Queries still
use raw SQL until the surface tickets (17-21) move them onto these tables.
"""

from sqlalchemy import (
    Boolean,
    Column,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    REAL,
    Table,
    Text,
    TIMESTAMP,
    UniqueConstraint,
    text,
)

metadata = MetaData()

_NOW = text("CURRENT_TIMESTAMP")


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
    Column("colors", Text),
    Column("color_identity", Text),
    Column("legalities", Text),
    Column("games", Text),
    Column("reserved", Boolean),
    Column("foil", Boolean),
    Column("nonfoil", Boolean),
    Column("finishes", Text),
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
    Column("prices", Text),
    Column("related_uris", Text),
    Column("purchase_uris", Text),
    Column("image_uris", Text),
    Column("card_faces", Text),
    _created_at(),
    Column("prices_updated_at", Text),
    Index("idx_cards_name", "name"),
    Index("idx_cards_set_id", "set_id"),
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
    UniqueConstraint("card_id", "is_foil"),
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
    Column("set_code", Text, ForeignKey("sets.code"), unique=True),
    _created_at(),
    _created_at("updated_at"),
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
    Column("key", Text, primary_key=True, nullable=True),
    Column("value", Text),
)
