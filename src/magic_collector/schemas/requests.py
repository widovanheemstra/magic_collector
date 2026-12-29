"""Request schemas: every route parses its input into one of these.

Invalid input becomes a ``ValidationError``; routes turn it into a flash
message (HTML) or ``{"errors": [...]}`` (JSON) with :func:`field_errors`.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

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
