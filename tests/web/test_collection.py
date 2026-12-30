import re

from conftest import stat_boxes


def _binder_tiles(html):
    """``(name, hidden)`` of every binder tile in the Binders section, in page order."""
    grid = html.split('id="bindersGrid"', 1)[1].split("</div>\n", 1)[0]
    tiles = re.findall(r'<a class="mc-binder-box"(.*?)</a>', grid, re.S)
    return [
        (re.search(r'class="mc-binder-name">([^<]+)<', t).group(1), " hidden" in t.split(">", 1)[0])
        for t in tiles
    ]


def test_collection_overview_shows_binders_and_totals(client, sample_data):
    resp = client.get("/collection")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert [name for name, _ in _binder_tiles(html)] == ["Favorites"]
    # Pool stats: 3+1+1+2 copies of 3 distinct cards.
    assert stat_boxes(html)["cards · 3 unique"] == "7"


def test_my_collection_is_not_a_binder_tile(client, sample_data):
    html = client.get("/collection").get_data(as_text=True)
    grid = html.split('id="bindersGrid"', 1)[1].split("</section>", 1)[0]
    assert "My Collection" not in grid
    assert f"/collection/{sample_data.my_collection_id}" not in html


def test_binders_section_holds_the_heading_new_binder_and_name_filter(client, sample_data):
    html = client.get("/collection").get_data(as_text=True)
    section = html.split('aria-labelledby="bindersHeading">', 1)[1]
    section = section.split("</section>", 1)[0]

    assert '<h2 class="mc-h2 mb-0" id="bindersHeading">Binders</h2>' in section
    assert 'data-bs-target="#newGroupModal"' in section
    assert 'placeholder="Filter binders by name…"' in section
    assert 'data-input-action="filter-binders"' in section
    # One filter box, and set rows are no longer filter targets.
    assert html.count('data-input-action="filter-') == 1
    sets = html.split('id="setsTable"', 1)[1]
    assert "data-filter-name" not in sets


def test_collection_page_has_no_view_toggle_and_no_subtitle(client, sample_data):
    html = client.get("/collection").get_data(as_text=True)
    assert "All cards" not in html
    assert "Binders &amp; sets" not in html
    assert "Filter owned cards, binders or sets" not in html


def test_old_all_cards_view_redirects_to_the_owned_page(client, sample_data):
    resp = client.get("/collection?view=cards")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/collection/owned")


def _more_link(html):
    """The classes of the "View all" link, or None when it is not rendered."""
    match = re.search(r'<div class="mc-binders-more([^"]*)">', html)
    return match.group(1).split() if match else None


def test_overview_renders_every_binder_and_lets_css_limit_the_rows(client, seed, sample_data):
    for n in range(12):
        seed.binder(f"Extra {n:02}")  # 13 binders with Favorites

    html = client.get("/collection").get_data(as_text=True)

    assert 'class="mc-binders-grid is-overview"' in html
    tiles = _binder_tiles(html)
    assert len(tiles) == 13
    assert not any(hidden for _, hidden in tiles)  # the CSS hides by width, not the server
    assert "View all 13 binders" in html
    # More than 12, 10, 8 and 3: the link shows at every width.
    assert _more_link(html) == ["has-more-12", "has-more-10", "has-more-8", "has-more-3"]


def test_view_all_link_only_shows_where_tiles_are_hidden(client, seed, sample_data):
    for n in range(8):
        seed.binder(f"Extra {n:02}")  # 9 binders with Favorites

    html = client.get("/collection").get_data(as_text=True)

    # 9 binders fit two rows of 6 or 5 columns, not of 4 columns or a phone.
    assert _more_link(html) == ["has-more-8", "has-more-3"]


def test_three_binders_need_no_view_all_link(client, seed, sample_data):
    seed.binder("Second")
    seed.binder("Third")

    html = client.get("/collection").get_data(as_text=True)

    assert _more_link(html) is None
    assert "View all" not in html


def test_view_all_shows_every_binder_without_the_overview_limit(client, seed, sample_data):
    for n in range(12):
        seed.binder(f"Extra {n:02}")

    html = client.get("/collection?binders=all").get_data(as_text=True)

    assert 'class="mc-binders-grid"' in html
    assert len(_binder_tiles(html)) == 13
    assert _more_link(html) is None


def test_binders_and_sets_are_sections_with_the_same_heading_markup(client, sample_data):
    html = client.get("/collection").get_data(as_text=True)
    assert '<section class="mc-section" aria-labelledby="bindersHeading">' in html
    assert '<section class="mc-section" aria-labelledby="setsHeading">' in html
    tools = html.split('<div class="mc-section-tools">', 1)[1].split("</div>\n</div>", 1)[0]
    assert 'id="binderFilter"' in tools
    assert 'data-bs-target="#newGroupModal"' in tools


def test_no_binders_shows_the_empty_state_without_a_filter(client, sample_data, db):
    db.execute("DELETE FROM collection_groups WHERE id = ?", (sample_data.binder_ids["favorites"],))
    db.commit()

    html = client.get("/collection").get_data(as_text=True)
    assert "No binders yet." in html
    assert 'id="binderFilter"' not in html


def test_collection_stats_show_cards_value_and_binders(client, seed, sample_data):
    seed.binder("Second")
    html = client.get("/collection").get_data(as_text=True)
    stats = stat_boxes(html)
    assert stats["cards · 3 unique"] == "7"
    assert stats["Collection value"] == "$7.75"
    # Favorites and Second; My Collection is the pool, not a binder.
    assert stats["Binders"] == "2"
    # The totals moved out of the page subtitle into the boxes.
    assert "mc-sub" not in html


def test_collection_stats_for_an_empty_collection(client):
    stats = stat_boxes(client.get("/collection").get_data(as_text=True))
    assert stats["cards · 0 unique"] == "0"
    assert stats["Collection value"] == "$0.00"
    assert stats["Binders"] == "0"
