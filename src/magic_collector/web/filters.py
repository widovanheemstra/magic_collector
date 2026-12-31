"""Jinja filters shared by every template."""

from datetime import datetime
from typing import Any

from flask import Flask
from markupsafe import Markup

from magic_collector.domain.card_images import image_credit_line, is_full_card_image
from magic_collector.domain.mana import split_mana_cost, symbol_code


def strftime_filter(timestamp: Any, format_string: str = "%Y-%m-%d %H:%M") -> str:
    """Format an ISO timestamp string or a datetime; "N/A" when there is none."""
    if not timestamp:
        return "N/A"
    try:
        value = (
            datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            if isinstance(timestamp, str)
            else timestamp
        )
        return str(value.strftime(format_string))
    except (ValueError, AttributeError):
        return str(timestamp)


def mana_symbols_filter(mana_cost: str | None) -> Markup:
    """Render ``{W}{U}{2}`` as Scryfall mana-symbol SVGs (hybrid ``{W/U}`` -> ``WU``)."""
    if not mana_cost:
        return Markup("")
    parts: list[Markup] = []
    for kind, part in split_mana_cost(mana_cost):
        if kind == "text":
            parts.append(Markup.escape(part))
        else:
            url = f"https://svgs.scryfall.io/card-symbols/{symbol_code(part)}.svg"
            alt_text = "{" + part + "}"
            parts.append(
                Markup(  # noqa: S704 - url and alt come from the symbol table / escaped below
                    '<img src="{}" alt="{}" class="mc-mana" loading="lazy" width="20" height="20">'
                ).format(url, alt_text)
            )
    return Markup("").join(parts)


def register(app: Flask) -> None:
    """Install the filters on the app."""
    app.add_template_filter(is_full_card_image, "full_card_image")
    app.add_template_filter(image_credit_line, "image_credit_line")
    app.add_template_filter(strftime_filter, "strftime")
    app.add_template_filter(mana_symbols_filter, "mana_symbols")
