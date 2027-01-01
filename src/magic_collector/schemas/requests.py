"""Request schemas: every route parses its input into one of these.

Invalid input becomes a ``ValidationError``; routes turn it into a flash
message (HTML) or ``{"errors": [...]}`` (JSON) with :func:`field_errors`.
"""

import re
from collections.abc import Iterable
from typing import Annotated, Literal, Protocol
from urllib.parse import urlencode

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from magic_collector.domain.deck_rules import MAX_ROW_QUANTITY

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


# Tile images must be shown under the strict CSP (img-src 'self' and Scryfall's image hosts).
TILE_IMAGE_PREFIXES = ("https://cards.scryfall.io/",)


def check_tile_image_url(value: str | None) -> str | None:
    """Accept a Scryfall card image or a path on this site (an upload); refuse other hosts."""
    if value is None:
        return None
    if value.startswith(TILE_IMAGE_PREFIXES):
        return value
    if value.startswith("/") and not value.startswith("//") and "\\" not in value:
        return value
    raise ValueError(
        "must be a Scryfall card image (https://cards.scryfall.io/...): "
        "pick a card or upload an image instead"
    )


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

    @field_validator("image_url")
    @classmethod
    def _allowed_tile_url(cls, value: str | None) -> str | None:
        return check_tile_image_url(value)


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


# --- Search ------------------------------------------------------------------------------

_TOKEN_SPLIT = re.compile(r"[,\s]+")
RARITIES = ("common", "uncommon", "rare", "mythic", "special", "bonus")
COLOR_CODES = ("W", "U", "B", "R", "G", "C")
SEARCH_PAGE_SIZE = 60


class QueryArgs(Protocol):
    """The part of a request's query string the search schema reads (``request.args``)."""

    def get(self, key: str) -> str | None:
        """First value of ``key``."""
        ...

    def getlist(self, key: str) -> list[str]:
        """Every value of ``key``."""
        ...


def _tokens(values: Iterable[str]) -> list[str]:
    out: list[str] = []
    for raw in values:
        for token in _TOKEN_SPLIT.split(raw.strip()):
            if token and token not in out:
                out.append(token)
    return out


def _number(raw: str) -> float | None:
    try:
        return float(raw) if raw else None
    except ValueError:
        return None


def _blank_is_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


class _StrictSearchArgs(BaseModel):
    """The checks :meth:`SearchQuery.from_args` applies with ``strict=True`` (JSON routes)."""

    cmc: float | None = Field(default=None, ge=0)
    price_min: float | None = Field(default=None, ge=0)
    price_max: float | None = Field(default=None, ge=0)
    rarity: list[Literal["common", "uncommon", "rare", "mythic"]] = Field(default_factory=list)
    colors: list[Literal["W", "U", "B", "R", "G", "C"]] = Field(default_factory=list)
    color_mode: Literal["exact", "commander", "any"] | None = None
    page: int | None = Field(default=None, ge=1)

    @field_validator("cmc", "price_min", "price_max", "color_mode", "page", mode="before")
    @classmethod
    def _blank(cls, value: object) -> object:
        return _blank_is_none(value)


class SearchQuery(BaseModel):
    """Every filter of ``/search`` and the deck builder's advanced search.

    Parsing is lenient (a bad number is ignored, an unknown rarity dropped),
    as the search page always did. Use :meth:`from_args` for a query string.
    """

    model_config = ConfigDict(frozen=True)

    q: str = ""
    card_name: str = ""
    card_text: str = ""
    card_type: str = ""
    abilities: str = ""
    sets: list[str] = Field(default_factory=list)
    rarities: list[str] = Field(default_factory=list)
    colors: list[str] = Field(default_factory=list)
    color_mode: Literal["exact", "commander"] = "exact"
    cmc_raw: str = ""
    price_min_raw: str = ""
    price_max_raw: str = ""
    owned: bool = False
    page: int = Field(default=1, ge=1)

    @property
    def cmc(self) -> float | None:
        """Mana value filter, or None when absent or not a number."""
        return _number(self.cmc_raw)

    @property
    def price_min(self) -> float | None:
        """Lower price bound, or None."""
        return _number(self.price_min_raw)

    @property
    def price_max(self) -> float | None:
        """Upper price bound, or None."""
        return _number(self.price_max_raw)

    def query_string(self, **overrides: str | None) -> str:
        """The query string that keeps every filter, with ``overrides`` applied (paging links)."""
        base: dict[str, str] = {}
        if self.card_name:
            base["name"] = self.card_name
        if self.card_text:
            base["text"] = self.card_text
        if self.card_type:
            base["type"] = self.card_type
        if self.abilities:
            base["abilities"] = self.abilities
        base.update(
            {
                "q": self.q,
                "set": ",".join(self.sets),
                "rarity": ",".join(self.rarities),
                "colors": ",".join(self.colors),
                "cmc": self.cmc_raw,
                "price_min": self.price_min_raw,
                "price_max": self.price_max_raw,
                "owned": "1" if self.owned else "",
            }
        )
        if self.color_mode != "exact":
            base["color_mode"] = self.color_mode
        base.update({k: v for k, v in overrides.items() if v is not None})
        return urlencode({k: v for k, v in base.items() if v})

    @classmethod
    def from_args(cls, args: QueryArgs, *, strict: bool = False) -> "SearchQuery":
        """Parse a query string: set, rarity and colour lists accept repeats and commas.

        Lenient by default (the ``/search`` page ignores a bad value). With
        ``strict=True`` a bad number, page, rarity, colour or colour mode raises
        ``ValidationError`` with one field error each, for the JSON routes.
        """
        if strict:
            raw_colors_strict = args.getlist("colors") or (
                [args.get("colors") or ""] if args.get("colors") else []
            )
            _StrictSearchArgs.model_validate(
                {
                    "cmc": args.get("cmc"),
                    "price_min": args.get("price_min"),
                    "price_max": args.get("price_max"),
                    "rarity": [t.lower() for t in _tokens(args.getlist("rarity"))],
                    "colors": [
                        "C" if t.upper() == "COLORLESS" else t.upper()
                        for t in _tokens(raw_colors_strict)
                    ],
                    "color_mode": (args.get("color_mode") or "").strip().lower(),
                    "page": args.get("page"),
                }
            )
        mode = (args.get("color_mode") or "exact").strip().lower()
        raw_colors = args.getlist("colors")
        if not raw_colors and args.get("colors"):
            raw_colors = [args.get("colors") or ""]
        colors: list[str] = []
        for token in _tokens(raw_colors):
            code = "C" if token.upper() == "COLORLESS" else token.upper()
            if code in COLOR_CODES and code not in colors:
                colors.append(code)
        try:
            page = max(1, int(args.get("page") or 1))
        except ValueError:
            page = 1
        return cls(
            q=(args.get("q") or "").strip(),
            card_name=(args.get("card_name") or args.get("name") or "").strip(),
            card_text=(args.get("text") or "").strip(),
            card_type=(args.get("type") or "").strip(),
            abilities=(args.get("abilities") or "").strip(),
            sets=[t.lower() for t in _tokens(args.getlist("set"))],
            rarities=[t.lower() for t in _tokens(args.getlist("rarity")) if t.lower() in RARITIES],
            colors=colors,
            color_mode="commander" if mode in ("commander", "any") else "exact",
            cmc_raw=(args.get("cmc") or "").strip(),
            price_min_raw=(args.get("price_min") or "").strip(),
            price_max_raw=(args.get("price_max") or "").strip(),
            owned=args.get("owned") == "1",
            page=page,
        )


class CardPickerQuery(BaseModel):
    """``GET /api/card_search``: the typed text and which cards to list first."""

    model_config = ConfigDict(frozen=True)

    q: str = ""
    scope: Literal["owned_first", "owned_only", "all"] = "owned_first"

    @field_validator("q", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        if value is None:
            return ""
        return value.strip() if isinstance(value, str) else value

    @field_validator("scope", mode="before")
    @classmethod
    def _default_scope(cls, value: object) -> object:
        return value or "owned_first"


# --- Selection mode ------------------------------------------------------------------------

MAX_SELECTION = 1000
_CARD_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _lenient_int(value: object) -> int | None:
    try:
        return int(value) if value not in (None, "") else None  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return None


class SelectionRequest(BaseModel):
    """The card ids of a selection-mode action.

    Empty and repeated ids are dropped (order kept). Every id must look like a
    card id (letters, digits, ``-`` and ``_``, up to 64 characters) and a
    selection holds at most 1000 cards.
    """

    model_config = ConfigDict(frozen=True)

    card_ids: list[str] = Field(default_factory=list, max_length=MAX_SELECTION)

    @field_validator("card_ids", mode="before")
    @classmethod
    def _clean_ids(cls, value: object) -> object:
        if value is None:
            return []
        if not isinstance(value, list):
            return value  # not a list: pydantic reports a field error
        seen: dict[str, None] = {}
        for item in value:
            if item:
                seen.setdefault(str(item), None)
        return list(seen)

    @field_validator("card_ids")
    @classmethod
    def _check_ids(cls, value: list[str]) -> list[str]:
        for card_id in value:
            if not _CARD_ID.match(card_id):
                raise ValueError(f"not a card id: {card_id[:20]!r}")
        return value


class DeleteBindersRequest(BaseModel):
    """``POST /collection_groups/delete``: the binders to delete in one go.

    Repeated ids are dropped (order kept); at least one id, at most 1000.
    """

    model_config = ConfigDict(frozen=True, strict=True)

    group_ids: list[int] = Field(min_length=1, max_length=MAX_SELECTION)

    @field_validator("group_ids")
    @classmethod
    def _unique(cls, value: list[int]) -> list[int]:
        return list(dict.fromkeys(value))


class BinderSelectionRequest(SelectionRequest):
    """``POST /api/selection/binder``: an existing binder or the name of a new one."""

    new_name: str = ""
    binder_id: int | None = None

    @field_validator("new_name", mode="before")
    @classmethod
    def _strip_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else ""

    @field_validator("binder_id", mode="before")
    @classmethod
    def _lenient_binder(cls, value: object) -> int | None:
        return _lenient_int(value)


class DeckSelectionRequest(SelectionRequest):
    """``POST /api/selection/deck``: an existing deck or the name of a new one."""

    new_name: str = ""
    deck_id: int | None = None

    @field_validator("new_name", mode="before")
    @classmethod
    def _strip_name(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else ""

    @field_validator("deck_id", mode="before")
    @classmethod
    def _lenient_deck(cls, value: object) -> int | None:
        return _lenient_int(value)


class ExportSelectionRequest(SelectionRequest):
    """``POST /api/selection/export``: the cards, and the set code used in the file name."""

    set_code: str = ""

    @field_validator("set_code", mode="before")
    @classmethod
    def _clean_code(cls, value: object) -> object:
        return re.sub(r"[^a-zA-Z0-9_-]+", "", str(value or "")).lower()


# --- Decks -----------------------------------------------------------------------------------

MAX_DECK_ROWS = 2000


def _strip(value: object) -> object:
    if value is None:
        return ""
    return value.strip() if isinstance(value, str) else value


class DeckLine(BaseModel):
    """One card line of a deck sent as JSON."""

    model_config = ConfigDict(frozen=True)

    name: str = ""
    quantity: int = Field(default=1, le=MAX_ROW_QUANTITY)
    is_sideboard: bool = False

    _clean_name = field_validator("name", mode="before")(_strip)


class AddDeckRequest(BaseModel):
    """``POST /add_deck``: a whole deck as JSON."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    format: str = ""
    main_deck: list[DeckLine] = Field(default_factory=list, max_length=MAX_DECK_ROWS)
    sideboard: list[DeckLine] = Field(default_factory=list, max_length=MAX_DECK_ROWS)

    _clean = field_validator("name", "description", "format", mode="before")(_strip)

    @field_validator("main_deck", "sideboard", mode="before")
    @classmethod
    def _none_is_empty(cls, value: object) -> object:
        return [] if value is None else value


class DeckIdRequest(BaseModel):
    """``POST /delete_deck``: the deck to delete."""

    model_config = ConfigDict(frozen=True)

    deck_id: int = Field(gt=0)


class DeckCoverRequest(BaseModel):
    """``POST /deck/<id>/cover``: use the art of a card in the deck as its cover."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, max_length=300)

    _clean = field_validator("name", mode="before")(_strip)


class DeckCardChange(BaseModel):
    """``POST /deck/<id>/cards``: set one card row of a deck (quantity 0 removes it).

    ``add`` puts ``quantity`` copies on top of the row instead (the builder's
    "+ Main" / "+ Side"); it needs at least one copy and cannot be a ``move``.
    """

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, max_length=300)
    quantity: int = Field(default=1, le=MAX_ROW_QUANTITY)
    is_sideboard: bool = False
    move: bool = False
    add: bool = False

    _clean = field_validator("name", mode="before")(_strip)

    @model_validator(mode="after")
    def _add_needs_copies(self) -> "DeckCardChange":
        if self.add and self.quantity < 1:
            raise ValueError("an add needs at least one copy")
        if self.add and self.move:
            raise ValueError("an add cannot also be a move")
        return self


#: The commanders a request may name (``domain/deck_rules.MAX_COMMANDERS``).
_Commanders = Annotated[
    list[Annotated[str, Field(max_length=300)]], Field(default_factory=list, max_length=2)
]


class DeckCommanderChange(BaseModel):
    """``POST /deck/<id>/commander``: mark (or unmark) a main-deck card as a commander."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, max_length=300)
    commander: bool = True

    _clean = field_validator("name", mode="before")(_strip)


class DraftDeckRequest(BaseModel):
    """``POST /api/deck/save_draft``: the unsaved template deck."""

    model_config = ConfigDict(frozen=True)

    name: str = "Untitled deck"
    description: str = ""
    format: str = ""
    image_url: str | None = Field(default=None, max_length=2048)
    cards: list[DeckLine] = Field(default_factory=list, max_length=MAX_DECK_ROWS)
    commanders: _Commanders

    _clean = field_validator("description", "format", mode="before")(_strip)

    @field_validator("name", mode="before")
    @classmethod
    def _default_name(cls, value: object) -> object:
        return (value.strip() if isinstance(value, str) else "") or "Untitled deck"

    @field_validator("image_url", mode="before")
    @classmethod
    def _blank_url(cls, value: object) -> object:
        return (value.strip() or None) if isinstance(value, str) else value

    @field_validator("image_url")
    @classmethod
    def _allowed_tile_url(cls, value: str | None) -> str | None:
        return check_tile_image_url(value)

    @field_validator("cards", mode="before")
    @classmethod
    def _none_is_empty(cls, value: object) -> object:
        return [] if value is None else value


class DraftPaste(BaseModel):
    """A pasted deck list for an unsaved deck: it replaces the deck's lines."""

    model_config = ConfigDict(frozen=True)

    main_deck_text: str = Field(default="", max_length=200_000)
    sideboard_text: str = Field(default="", max_length=200_000)


class DraftViewRequest(BaseModel):
    """``POST /api/deck/draft_view``: the lines of an unsaved deck, and one change to apply."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(default="Untitled deck", max_length=200)
    format: str = Field(default="", max_length=100)
    description: str = Field(default="", max_length=5000)
    cards: list[DeckLine] = Field(default_factory=list, max_length=MAX_DECK_ROWS)
    commanders: _Commanders
    change: DeckCardChange | None = None
    paste: DraftPaste | None = None
    commander: DeckCommanderChange | None = None

    _clean = field_validator("format", "description", mode="before")(_strip)

    @model_validator(mode="after")
    def _one_edit(self) -> "DraftViewRequest":
        edits = [e for e in (self.change, self.paste, self.commander) if e is not None]
        if len(edits) > 1:
            raise ValueError("send one change, pasted list or commander mark, not more")
        return self

    @field_validator("name", mode="before")
    @classmethod
    def _default_name(cls, value: object) -> object:
        return (value.strip() if isinstance(value, str) else "") or "Untitled deck"


class DeckRename(BaseModel):
    """``POST /api/deck/<id>/rename``."""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, max_length=200)

    _clean = field_validator("name", mode="before")(_strip)


class UpdateDeckForm(BaseModel):
    """``POST /update_deck``: the deck editor's form.

    ``main_deck_text`` and ``sideboard_text`` are None when the form did not
    send them: a header-only save then leaves the cards alone.
    """

    model_config = ConfigDict(frozen=True)

    deck_id: int | None = None
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    format: str = ""
    main_deck_text: str | None = Field(default=None, max_length=200_000)
    sideboard_text: str | None = Field(default=None, max_length=200_000)
    image_url: str | None = Field(default=None, max_length=2048)

    _clean = field_validator("name", "description", "format", mode="before")(_strip)

    @field_validator("deck_id", mode="before")
    @classmethod
    def _blank_id(cls, value: object) -> object:
        return None if value in (None, "") else value

    @field_validator("main_deck_text", "sideboard_text", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("image_url", mode="before")
    @classmethod
    def _blank_url(cls, value: object) -> object:
        return (value.strip() or None) if isinstance(value, str) else value

    @field_validator("image_url")
    @classmethod
    def _allowed_tile_url(cls, value: str | None) -> str | None:
        return check_tile_image_url(value)

    @property
    def header_only(self) -> bool:
        """True when only the deck header was sent (no card lists)."""
        return self.main_deck_text is None and self.sideboard_text is None


# --- Accounts ---------------------------------------------------------------------------------

USERNAME_PATTERN = r"^[A-Za-z0-9_.-]{3,64}$"
MIN_PASSWORD = 10
MAX_PASSWORD = 256


class LoginForm(BaseModel):
    """``POST /login``."""

    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD)
    next: str | None = Field(default=None, max_length=2048)

    @field_validator("username", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class NewPassword(BaseModel):
    """A new password typed twice."""

    password: str = Field(min_length=MIN_PASSWORD, max_length=MAX_PASSWORD)
    confirm: str = Field(max_length=MAX_PASSWORD)

    @field_validator("confirm")
    @classmethod
    def _same(cls, value: str, info: ValidationInfo) -> str:
        if "password" in info.data and value != info.data["password"]:
            raise ValueError("the two passwords are not the same")
        return value


class ChangePasswordForm(NewPassword):
    """``POST /account/password``."""

    current: str = Field(min_length=1, max_length=MAX_PASSWORD)


class SignupForm(NewPassword):
    """``POST /signup`` (only when ``ALLOW_SIGNUP`` is on)."""

    username: str = Field(pattern=USERNAME_PATTERN)
    email: str | None = Field(default=None, max_length=254)

    @field_validator("username", "email", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value
