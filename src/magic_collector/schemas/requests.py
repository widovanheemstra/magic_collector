"""Request schemas: every route parses its input into one of these.

Invalid input becomes a ``ValidationError``; routes turn it into a flash
message (HTML) or ``{"errors": [...]}`` (JSON) with :func:`field_errors`.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

Currency = Literal["USD", "EUR"]
Theme = Literal["light", "dark", "system"]


class FieldError(BaseModel):
    """One problem with one input field."""

    field: str
    message: str


def field_errors(exc: ValidationError) -> list[FieldError]:
    """Flatten a ``ValidationError`` into ``[{field, message}]`` for a response."""
    return [
        FieldError(field=".".join(str(part) for part in err["loc"]), message=err["msg"])
        for err in exc.errors()
    ]


class CurrencyChoice(BaseModel):
    """``/set_currency/<currency>``: case-insensitive display currency."""

    model_config = ConfigDict(frozen=True)

    currency: Currency

    @field_validator("currency", mode="before")
    @classmethod
    def _upper(cls, value: object) -> object:
        return value.strip().upper() if isinstance(value, str) else value


class ThemeChoice(BaseModel):
    """``/set_theme/<theme>``: case-insensitive display theme."""

    model_config = ConfigDict(frozen=True)

    theme: Theme

    @field_validator("theme", mode="before")
    @classmethod
    def _lower(cls, value: object) -> object:
        return value.strip().lower() if isinstance(value, str) else value


# --- Catalog (sets, cards) -------------------------------------------------------


class SetCodeChoice(BaseModel):
    """``/fetch_cards/<set_code>`` and ``/add_set_to_collection/<set_code>``."""

    model_config = ConfigDict(frozen=True)

    set_code: str = Field(min_length=1, max_length=32)

    @field_validator("set_code", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class CardNameQuery(BaseModel):
    """``/api/card_names?q=``: the typed prefix. Fewer than 2 characters finds nothing."""

    model_config = ConfigDict(frozen=True)

    q: str = ""

    @field_validator("q", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        if value is None:
            return ""
        return value.strip() if isinstance(value, str) else value


class CardByNameQuery(BaseModel):
    """``/api/card_by_name?name=``: the card name to look up (required)."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1)

    @field_validator("name", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


# --- Collection (pool, binders, bulk add) ----------------------------------------


class AddToCollectionRequest(BaseModel):
    """``POST /add_to_collection``: add copies of a printing to the pool."""

    model_config = ConfigDict(frozen=True)

    card_id: str = Field(min_length=1)
    quantity: int = Field(default=1, gt=0, le=100_000)
    is_foil: bool = False
    group_id: int | None = None


class UpdateQuantityRequest(BaseModel):
    """``POST /update_collection_quantity``: set the exact pool quantity (0 removes)."""

    model_config = ConfigDict(frozen=True)

    card_id: str = Field(min_length=1)
    quantity: int = Field(default=0, le=100_000)
    is_foil: bool = False
    group_id: int | None = None


class BinderCardRequest(BaseModel):
    """``POST /collection_groups/<id>/cards/add|remove``: one card id (JSON or form)."""

    model_config = ConfigDict(frozen=True)

    card_id: str = Field(min_length=1)


class BinderForm(BaseModel):
    """Create or edit a binder: a name and an optional image URL."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, max_length=200)
    image_url: str | None = Field(default=None, max_length=2048)

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else (value or "")

    @field_validator("image_url", mode="before")
    @classmethod
    def _strip_url(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value


class ResolveCardsRequest(BaseModel):
    """``POST /api/resolve_cards``: pasted bulk-add lines."""

    model_config = ConfigDict(frozen=True)

    lines: list[str] = Field(default_factory=list, max_length=2000)
    force_foil: bool = False

    @field_validator("lines", mode="before")
    @classmethod
    def _none_is_empty(cls, value: object) -> object:
        return [] if value is None else value


class BulkAddItem(BaseModel):
    """One resolved card in a bulk add. Rows without an id or a positive quantity are skipped."""

    model_config = ConfigDict(frozen=True)

    card_id: str | None = None
    quantity: int = Field(default=1, le=100_000)
    is_foil: bool = False


class BulkAddRequest(BaseModel):
    """``POST /bulk_add``: resolved cards and the binder that receives them."""

    model_config = ConfigDict(frozen=True)

    group_id: int
    cards: list[BulkAddItem] = Field(default_factory=list, max_length=2000)

    @field_validator("cards", mode="before")
    @classmethod
    def _none_is_empty(cls, value: object) -> object:
        return [] if value is None else value
