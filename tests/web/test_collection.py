from conftest import stat_boxes


def test_collection_overview_shows_binders_and_totals(client, sample_data):
    resp = client.get("/collection")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "My Collection" in html
    assert "Favorites" in html
    # Header stats across both binders: 3+1+1+2 copies, 3 distinct names.
    assert stat_boxes(html)["cards · 3 unique"] == "7"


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
