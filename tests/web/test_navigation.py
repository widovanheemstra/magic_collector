import re

import pytest


def _href_before_label(html, label):
    """Return the href of the nav anchor containing `label`, or None."""
    for anchor in re.findall(r"<a\b[^>]*>.*?</a>", html, flags=re.S):
        if f"<span>{label}</span>" in anchor:
            match = re.search(r'href="([^"]+)"', anchor)
            if match:
                return match.group(1)
    return None


def _section_labels(html, container_class):
    """Labels of the section nav items in `container_class`, in order."""
    blocks = re.findall(r"<(?:nav|aside)\b[^>]*>.*?</(?:nav|aside)>", html, flags=re.S)
    block = next((b for b in blocks if container_class in b), "")
    anchors = re.findall(
        r'<a\b[^>]*class="[^"]*\b(?:mc-nav-item|mc-tab)\b[^"]*"[^>]*>.*?</a>', block, flags=re.S
    )
    return [re.search(r"<span>([^<]+)</span>", a).group(1) for a in anchors]


def _active_section(html):
    for pattern in (
        r'<a class="mc-nav-item is-active"[^>]*>.*?<span>([^<]+)</span>',
        r'<a class="mc-tab is-active"[^>]*>.*?<span>([^<]+)</span>',
    ):
        match = re.search(pattern, html, flags=re.S)
        if match:
            return match.group(1)
    return None


@pytest.fixture
def home_html(client):
    resp = client.get("/")
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def test_desktop_sidebar_sections_follow_spec_order(home_html):
    assert _section_labels(home_html, "mc-sidebar") == [
        "Home",
        "Sets",
        "Collection",
        "Decks",
        "Deck Builder",
        "Advanced search",
    ]


def test_mobile_tab_bar_follows_same_section_order(home_html):
    assert _section_labels(home_html, "mc-tabbar") == [
        "Home",
        "Sets",
        "Collection",
        "Decks",
        "Deck Builder",
        "Advanced search",
    ]


def test_quick_find_stays_below_title_and_add_cards_and_footer_unchanged(home_html):
    sidebar = re.search(r'<aside class="mc-sidebar".*?</aside>', home_html, flags=re.S).group(0)
    brand = sidebar.index("mc-brand")
    quickfind = sidebar.index("mc-quickfind")
    nav = sidebar.index("mc-nav")
    add_btn = sidebar.index("mc-add-btn")
    footer = sidebar.index("mc-sidebar-foot")
    assert brand < quickfind < nav < add_btn < footer
    assert "Add cards" in sidebar
    assert "EUR €" in sidebar and "USD $" in sidebar and "Settings" in sidebar


def test_deck_builder_menu_item_opens_create_deck_flow(client, home_html):
    href = _href_before_label(home_html, "Deck Builder")
    assert href == "/deck/new"
    resp = client.get(href)
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Untitled deck" in html
    assert _active_section(html) == "Deck Builder"


def test_active_section_highlighting_matches_sections(client, sample_data):
    decks_html = client.get("/decks").get_data(as_text=True)
    assert _active_section(decks_html) == "Decks"
    builder_html = client.get(f"/deck/{sample_data.deck_id}").get_data(as_text=True)
    assert _active_section(builder_html) == "Deck Builder"
    sets_html = client.get("/sets").get_data(as_text=True)
    assert _active_section(sets_html) == "Sets"


def test_spa_sidebar_sync_attributes_match_new_section_prefixes(home_html):
    sidebar = re.search(r'<aside class="mc-sidebar".*?</aside>', home_html, flags=re.S).group(0)
    anchors = re.findall(r'<a\b[^>]*class="[^"]*mc-nav-item[^"]*"[^>]*>', sidebar)
    by_label = {}
    for anchor in anchors:
        label = re.search(r"<span>([^<]+)</span>", sidebar[sidebar.index(anchor) :]).group(1)
        by_label[label] = anchor
    assert 'data-spa-exact="/decks"' in by_label["Decks"]
    assert 'data-spa-prefix="/deck/"' in by_label["Deck Builder"]
    assert 'data-spa-exact="/decks"' in by_label["Decks"]
    assert 'data-spa-exact="/sets"' in by_label["Sets"]
    assert 'data-spa-exact="/search"' in by_label["Advanced search"]


def _tabbar(html):
    match = re.search(r'<nav[^>]*class="[^"]*mc-tabbar.*?</nav>', html, flags=re.S)
    assert match, "tab bar missing"
    return match.group(0)


def test_mobile_tab_bar_has_a_logout_button_when_logged_in(home_html):
    tabbar = _tabbar(home_html)
    assert 'action="/logout"' in tabbar and 'name="csrf_token"' in tabbar
    assert 'href="/login"' not in tabbar


def test_mobile_tab_bar_offers_login_to_visitors(anon_client):
    tabbar = _tabbar(anon_client.get("/sets").get_data(as_text=True))
    assert 'href="/login"' in tabbar and 'action="/logout"' not in tabbar
