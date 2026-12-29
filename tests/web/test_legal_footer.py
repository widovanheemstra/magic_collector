"""Fan Content disclaimer and Scryfall credit appear on every page (ticket 03, C7/C12)."""

import json
import re
from pathlib import Path

import pytest

DISCLAIMER = (
    "Magic Collector is unofficial Fan Content permitted under the Fan Content Policy. "
    "Not approved/endorsed by Wizards. Portions of the materials used are property of "
    "Wizards of the Coast. ©Wizards of the Coast LLC."
)
CREDIT = "Card data and images provided by Scryfall. Prices are estimates; no guarantee."
POLICY_URL = "https://company.wizards.com/en/legal/fancontentpolicy"

README = Path(__file__).resolve().parents[2] / "README.md"
STATIC = Path(__file__).resolve().parents[2] / "src" / "magic_collector" / "static"


def _text(html):
    """Visible text with tags dropped and whitespace collapsed."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html)).strip()


def _page_urls(sample_data):
    d = sample_data
    return [
        "/",
        "/sets",
        "/cards/tst",
        f"/card/{d.card_ids['ember']}",
        "/collection",
        f"/collection/{d.my_collection_id}",
        f"/collection/{d.binder_ids['favorites']}",
        "/search",
        "/search?q=ember",
        "/settings",
        "/theme-demo",
        "/decks",
        f"/deck/{d.deck_id}",
        "/deck/new",
        f"/deck/{d.deck_id}/edit",
    ]


def test_every_page_shows_the_disclaimer_and_scryfall_credit(client, sample_data):
    for url in _page_urls(sample_data):
        response = client.get(url, follow_redirects=True)
        assert response.status_code == 200, url
        html = response.get_data(as_text=True)
        text = _text(html)
        assert DISCLAIMER in text, url
        assert CREDIT in text, url
        assert 'href="https://scryfall.com' in html, url
        assert f'href="{POLICY_URL}"' in html, url


def test_readme_has_a_legal_section_with_the_disclaimer():
    readme = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", README.read_text(encoding="utf-8"))
    assert "## Legal" in readme
    assert DISCLAIMER in re.sub(r"\s+", " ", readme)
    assert CREDIT in re.sub(r"\s+", " ", readme)


def test_web_manifest_has_no_wizards_or_scryfall_branding():
    manifest = json.loads((STATIC / "site.webmanifest").read_text())
    blob = json.dumps(manifest).lower()
    assert "wizards" not in blob and "scryfall" not in blob
