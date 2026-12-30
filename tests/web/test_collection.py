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
    section = html.split('<section class="mc-section" aria-labelledby="bindersHeading">', 1)[1]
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


def test_ten_recent_binders_then_view_all(client, seed, sample_data):
    for n in range(11):
        seed.binder(f"Extra {n:02}")  # 12 binders with Favorites

    html = client.get("/collection").get_data(as_text=True)
    tiles = _binder_tiles(html)
    assert len(tiles) == 12
    assert [hidden for _, hidden in tiles].count(False) == 10
    assert all(hidden for _, hidden in tiles[10:])
    assert "View all 12 binders" in html

    every = _binder_tiles(client.get("/collection?binders=all").get_data(as_text=True))
    assert not any(hidden for _, hidden in every)


def test_ten_binders_need_no_view_all_link(client, seed, sample_data):
    for n in range(9):
        seed.binder(f"Extra {n:02}")  # 10 binders with Favorites

    html = client.get("/collection").get_data(as_text=True)
    assert not any(hidden for _, hidden in _binder_tiles(html))
    assert "View all" not in html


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
