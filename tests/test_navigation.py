import re

import pytest


def _href_before_label(html, label):
    """Return the href of the anchor containing `label`, or None."""
    for anchor in re.findall(r'<a\b[^>]*>.*?</a>', html, flags=re.S):
        if f'>{label}<' in anchor or f'<span>{label}</span>' in anchor:
            match = re.search(r'href="([^"]+)"', anchor)
            if match:
                return match.group(1)
    return None


def _labels_in_nav(html, class_name):
    """Labels of the nav links with `class_name`, in document order."""
    nav = re.search(rf'<(?:nav|aside)[^>]*>.*?</(?:nav|aside)>', html, flags=re.S)
    # Grab the specific nav/aside containing the class instead of the first one.
    blocks = re.findall(r'<(?:nav|aside)\b[^>]*>.*?</(?:nav|aside)>', html, flags=re.S)
    block = next((b for b in blocks if class_name in b), '')
    labels = re.findall(r'<span>([^<]+)</span>', block)
    return labels


@pytest.fixture
def home_html(client):
    resp = client.get('/')
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def test_desktop_sidebar_sections_follow_spec_order(home_html):
    labels = _labels_in_nav(home_html, 'mc-sidebar')
    expected = ['Home', 'Sets', 'Collection', 'Decks', 'Deck Builder', 'Advanced search']
    assert [label for label in labels if label in expected] == expected


def test_quick_find_stays_below_title_and_add_cards_and_footer_unchanged(home_html):
    sidebar = re.search(r'<aside class="mc-sidebar".*?</aside>', home_html, flags=re.S).group(0)
    brand = sidebar.index('mc-brand')
    quickfind = sidebar.index('mc-quickfind')
    nav = sidebar.index('mc-nav')
    add_btn = sidebar.index('mc-add-btn')
    footer = sidebar.index('mc-sidebar-foot')
    assert brand < quickfind < nav < add_btn < footer
    assert 'Add cards' in sidebar
    assert 'EUR €' in sidebar and 'USD $' in sidebar and 'Settings' in sidebar


def test_mobile_tab_bar_follows_same_section_order(home_html):
    labels = _labels_in_nav(home_html, 'mc-tabbar')
    expected = ['Home', 'Sets', 'Collection', 'Decks', 'Deck Builder', 'Advanced search']
    assert [label for label in labels if label in expected] == expected


def test_deck_builder_menu_item_opens_create_deck_flow(client, home_html):
    href = _href_before_label(home_html, 'Deck Builder')
    assert href == '/deck/new'
    resp = client.get(href)
    assert resp.status_code == 302
    assert '/deck/' in resp.headers['Location']
    # Following the redirect creates a new deck and opens the builder.
    builder = client.get(resp.headers['Location'])
    assert builder.status_code == 200


def test_deck_builder_is_highlighted_for_the_create_route(client, sample_data):
    # The create route redirects away, so verify server-side mapping directly.
    import app as app_module

    assert app_module.NAV_ACTIVE_BY_ENDPOINT['deck_new'] == 'deck_builder'
    # Decks remains highlighted on an existing deck page.
    html = client.get(f'/deck/{sample_data.deck_id}').get_data(as_text=True)
    assert re.search(r'class="mc-nav-item is-active"[^>]*>\s*<i[^>]*></i><span>Decks</span>', html)


def test_spa_sidebar_sync_uses_new_section_prefixes(home_html):
    sidebar = re.search(r'<aside class="mc-sidebar".*?</aside>', home_html, flags=re.S).group(0)
    assert 'data-spa-exact="/deck/new"' in sidebar
    assert 'data-spa-prefix="/deck"' in sidebar
    assert 'data-spa-exact="/sets"' in sidebar
    assert 'data-spa-exact="/search"' in sidebar
