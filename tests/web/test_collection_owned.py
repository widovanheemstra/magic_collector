"""Collection overhaul ticket 04: /collection/owned, the pool as a searchable grid.

Seam: the Flask test client. Assertions are the rendered page, links and
redirects; never internal calls.
"""

import re

from conftest import stat_boxes


def _tile_ids(html):
    """Card ids of the tiles in the owned grid, in page order."""
    grid = html.split('id="ownedCards"', 1)[1]
    return re.findall(r'class="mc-card-tile" data-card-id="([^"]+)"', grid)


def test_owned_page_shows_only_pool_cards(client, seed, sample_data):
    seed.card("Unowned Wonder", set_code="tst", collector_number="50")

    resp = client.get("/collection/owned")

    assert resp.status_code == 200
    ids = _tile_ids(resp.get_data(as_text=True))
    assert sorted(ids) == sorted(sample_data.card_ids.values())


def test_owned_is_forced_whatever_the_owned_parameter_says(client, seed, sample_data):
    unowned = seed.card("Unowned Wonder", set_code="tst", collector_number="50")

    html = client.get("/collection/owned?owned=0").get_data(as_text=True)

    assert unowned not in _tile_ids(html)


def test_owned_page_filters_with_the_advanced_search_parameters(client, sample_data):
    ids = sample_data.card_ids
    cases = {
        "set=xyz": {ids["tide"]},
        "rarity=uncommon": {ids["tide"]},
        "type=Instant": {ids["ember"]},
        "colors=R&color_mode=exact": {ids["ember"]},
        "card_name=steel": {ids["steel"]},
    }
    for qs, expected in cases.items():
        html = client.get(f"/collection/owned?{qs}").get_data(as_text=True)
        assert set(_tile_ids(html)) == expected, qs


def test_owned_page_paginates_and_keeps_the_filters(client, seed):
    seed.set("tst", "Test Set")
    for n in range(61):
        card = seed.card(f"Bulk Card {n:02}", set_code="tst", collector_number=str(n))
        seed.quantity(card, 1)

    page_one_all = client.get("/collection/owned").get_data(as_text=True)
    page_two = client.get("/collection/owned?page=2").get_data(as_text=True)

    assert len(_tile_ids(page_one_all)) == 60
    assert len(_tile_ids(page_two)) == 1
    assert 'aria-label="Collection pages"' in page_one_all


def test_pagination_links_keep_the_search_filters(client, seed):
    seed.set("tst", "Test Set")
    for n in range(61):
        card = seed.card(f"Bulk Card {n:02}", set_code="tst", collector_number=str(n))
        seed.quantity(card, 1)

    html = client.get("/collection/owned?card_name=bulk").get_data(as_text=True)

    nav = html.split('aria-label="Collection pages"', 1)[1].split("</nav>", 1)[0]
    assert re.search(r'href="\?[^"]*name=bulk[^"]*page=2', nav.replace("&amp;", "&"))


def test_owned_page_hides_the_owned_checkbox_and_searches_itself(client, sample_data):
    html = client.get("/collection/owned").get_data(as_text=True)

    assert 'name="owned"' not in html
    assert "My collection only" not in html
    assert 'action="/collection/owned"' in html


def test_owned_page_has_steppers_and_selection_mode(client, sample_data):
    tide = sample_data.card_ids["tide"]

    html = client.get("/collection/owned").get_data(as_text=True)

    # Tide has 2 non-foil pool copies in sample_data.
    assert f'id="qty-{tide}-0" data-finish="0">2<' in html
    assert "js/quantity-steppers.js" in html
    config = re.search(r'id="selection-config">([^<]+)<', html).group(1)
    assert '"scope": "owned-' in config
    assert '"container": "#ownedCards"' in config


def test_owned_page_tile_links_lead_back_to_it(client, sample_data):
    ember = sample_data.card_ids["ember"]
    html = client.get("/collection/owned").get_data(as_text=True)
    assert f"/card/{ember}?from=owned" in html

    detail = client.get(f"/card/{ember}?from=owned").get_data(as_text=True)
    assert 'href="/collection/owned">← Back to Collection' in detail


def test_old_my_collection_url_redirects_to_the_owned_page(client, sample_data):
    resp = client.get(f"/collection/{sample_data.my_collection_id}")

    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/collection/owned")


def test_cards_stat_boxes_link_to_the_owned_page(client, sample_data):
    for path in ("/", "/collection"):
        html = client.get(path).get_data(as_text=True)
        box = re.search(
            r'<a class="mc-home-stat" href="([^"]+)">\s*<span class="mc-stat-num">7</span>', html
        )
        assert box and box.group(1) == "/collection/owned", path
        assert stat_boxes(html)["cards · 3 unique"] == "7"


def test_another_users_pool_is_not_shown(client, seed, sample_data):
    client.login_as(seed.user("intruder"))

    html = client.get("/collection/owned").get_data(as_text=True)

    assert 'id="ownedCards"' not in html
    assert "No owned cards match" in html


def test_owned_page_requires_login(anon_client):
    resp = anon_client.get("/collection/owned")
    assert resp.status_code in (302, 401)
