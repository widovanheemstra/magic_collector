"""The Scryfall mirror: sets, cards, keywords and the append-only history tables."""

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Mapped

from magic_collector import schema
from magic_collector.models.base import Base


class CardSet(Base):
    """A Scryfall set (``sets`` table)."""

    __table__ = schema.sets

    id: Mapped[str]
    code: Mapped[str | None]
    name: Mapped[str | None]
    set_type: Mapped[str | None]
    released_at: Mapped[str | None]
    block_code: Mapped[str | None]
    block: Mapped[str | None]
    parent_set_code: Mapped[str | None]
    card_count: Mapped[int | None]
    digital: Mapped[bool | None]
    foil_only: Mapped[bool | None]
    nonfoil_only: Mapped[bool | None]
    scryfall_uri: Mapped[str | None]
    uri: Mapped[str | None]
    icon_svg_uri: Mapped[str | None]
    search_uri: Mapped[str | None]
    printed_size: Mapped[int | None]
    created_at: Mapped[datetime | None]


class Card(Base):
    """One printing of a card (``cards`` table).

    The JSON columns (``colors``, ``legalities``, ``prices``, ``image_uris``,
    ``card_faces`` ...) read as Python dicts and lists.
    """

    __table__ = schema.cards

    id: Mapped[str]
    name: Mapped[str | None]
    mana_cost: Mapped[str | None]
    cmc: Mapped[float | None]
    type_line: Mapped[str | None]
    oracle_text: Mapped[str | None]
    power: Mapped[str | None]
    toughness: Mapped[str | None]
    colors: Mapped[Any]
    color_identity: Mapped[Any]
    legalities: Mapped[Any]
    games: Mapped[Any]
    reserved: Mapped[bool | None]
    foil: Mapped[bool | None]
    nonfoil: Mapped[bool | None]
    finishes: Mapped[Any]
    oversized: Mapped[bool | None]
    promo: Mapped[bool | None]
    reprint: Mapped[bool | None]
    variation: Mapped[bool | None]
    set_id: Mapped[str | None]
    set_code: Mapped[str | None]
    set_name: Mapped[str | None]
    collector_number: Mapped[str | None]
    rarity: Mapped[str | None]
    artist: Mapped[str | None]
    border_color: Mapped[str | None]
    frame: Mapped[str | None]
    full_art: Mapped[bool | None]
    textless: Mapped[bool | None]
    booster: Mapped[bool | None]
    story_spotlight: Mapped[bool | None]
    edhrec_rank: Mapped[int | None]
    penny_rank: Mapped[int | None]
    prices: Mapped[Any]
    related_uris: Mapped[Any]
    purchase_uris: Mapped[Any]
    image_uris: Mapped[Any]
    card_faces: Mapped[Any]
    created_at: Mapped[datetime | None]
    prices_updated_at: Mapped[str | None]


class CardKeyword(Base):
    """A keyword ability of a card (``card_keywords`` table)."""

    __table__ = schema.card_keywords

    card_id: Mapped[str]
    keyword: Mapped[str]


class CardLegalityHistory(Base):
    """One recorded legality of a card in a format (append-only)."""

    __table__ = schema.card_legalities_history

    id: Mapped[int]
    card_id: Mapped[str | None]
    format_name: Mapped[str | None]
    legality_status: Mapped[str | None]
    recorded_at: Mapped[datetime | None]


class CardPriceHistory(Base):
    """One recorded price of a card (append-only)."""

    __table__ = schema.card_prices_history

    id: Mapped[int]
    card_id: Mapped[str | None]
    price_type: Mapped[str | None]
    price_value: Mapped[str | None]
    currency: Mapped[str | None]
    recorded_at: Mapped[datetime | None]
