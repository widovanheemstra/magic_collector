"""The new (Svelte) deck builder on its own route until cut-over (ADR 0009).

``/deck/<id>/builder`` and ``/deck/new/builder`` render a Jinja page with a
mount element, the builder view in a ``deck-builder-data`` JSON block, and the
built bundle. The old builder on ``/deck/<id>`` is covered by
``test_deck_builder.py``. The component itself is checked in a browser.
"""

import json
import re
from pathlib import Path

import pytest

from magic_collector.schemas.responses import DeckBuilderView


def _builder_data(html):
    """The page's JSON block (id "deck-builder-data")."""
    match = re.search(
        r'<script type="application/json" id="deck-builder-data">(.*?)</script>', html, re.S
    )
    assert match, "deck-builder-data block not found"
    return json.loads(match.group(1))


def _by_name(rows):
    return {r["name"]: r for r in rows}


def test_saved_deck_view_lists_both_zones_with_quantities_prices_and_totals(client, sample_data):
    response = client.get(f"/deck/{sample_data.deck_id}/builder")
    assert response.status_code == 200
    view = _builder_data(response.get_data(as_text=True))

    assert view["id"] == sample_data.deck_id and view["is_new"] is False
    assert view["name"] == "Test Burn" and view["format"] == "standard"
    main = _by_name(view["main"])
    assert set(main) == {"Ember Bolt", "Tide Caller"}
    assert main["Ember Bolt"]["quantity"] == 4
    assert main["Ember Bolt"]["price"] == 0.25 and main["Ember Bolt"]["line_value"] == 1.0
    assert main["Tide Caller"]["line_value"] == 3.0
    assert main["Ember Bolt"]["mana_cost"] == "{R}"
    side = _by_name(view["sideboard"])
    assert side["Steel Guardian"]["quantity"] == 1 and side["Steel Guardian"]["line_value"] == 3.0
    assert (view["main_total"], view["side_total"], view["total_cards"]) == (6, 1, 7)
    assert view["value"] == 7.0 and view["currency_symbol"] == "$"


def test_new_deck_view_is_an_empty_unsaved_deck_and_stores_nothing(client, db):
    response = client.get("/deck/new/builder")
    assert response.status_code == 200
    view = _builder_data(response.get_data(as_text=True))
    assert view["id"] is None and view["is_new"] is True
    assert view["name"] == "Untitled deck"
    assert view["main"] == [] and view["sideboard"] == []
    assert (view["main_total"], view["side_total"], view["total_cards"], view["value"]) == (
        0,
        0,
        0,
        0,
    )
    assert db.execute("SELECT COUNT(*) FROM decks").fetchone()[0] == 0


def test_the_view_uses_the_display_currency(client, sample_data):
    client.set_cookie("currency", "EUR")
    view = _builder_data(client.get(f"/deck/{sample_data.deck_id}/builder").get_data(as_text=True))
    assert view["currency_symbol"] == "€"
    assert _by_name(view["main"])["Ember Bolt"]["price"] == 0.20


@pytest.mark.parametrize("path", ["/deck/{id}/builder", "/deck/new/builder"])
def test_the_page_data_is_exactly_the_response_model(client, sample_data, path):
    # frontend/deck-builder/src/lib/api.ts mirrors DeckBuilderView; the block must match it.
    html = client.get(path.format(id=sample_data.deck_id)).get_data(as_text=True)
    data = _builder_data(html)
    assert DeckBuilderView.model_validate(data).model_dump() == data


def test_an_unknown_deck_is_404(client):
    assert client.get("/deck/999999/builder").status_code == 404


# --- The bundle (ADR 0009, sections 3 and 7) ------------------------------------------------

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "src" / "magic_collector" / "static" / "build"
SOURCES = ROOT / "frontend" / "deck-builder" / "src"


def test_the_page_loads_the_committed_bundle_into_the_mount_element(client, sample_data):
    html = client.get(f"/deck/{sample_data.deck_id}/builder").get_data(as_text=True)
    assert 'id="deckBuilderRoot"' in html
    assert re.search(r'<link rel="stylesheet" href="/static/build/deck-builder\.css\?v=\d+">', html)
    assert re.search(r'<script defer src="/static/build/deck-builder\.js\?v=\d+"></script>', html)
    # Committed, so a clone with `uv sync` and no Node still has the builder.
    assert (BUILD / "deck-builder.js").stat().st_size > 0
    assert (BUILD / "deck-builder.css").stat().st_size > 0


def test_the_bundle_stylesheet_has_no_data_urls():
    # font-src and style-src allow only this site; no imported asset may be inlined.
    assert "data:" not in (BUILD / "deck-builder.css").read_text()


def test_components_use_no_style_attribute_and_no_raw_html():
    # A style attribute is blocked by the CSP; {@html} is the Svelte form of |safe.
    offenders = []
    for path in SOURCES.rglob("*.svelte"):
        text = path.read_text()
        if re.search(r"\sstyle\s*=", text) or "{@html" in text:
            offenders.append(path.name)
    assert offenders == []
