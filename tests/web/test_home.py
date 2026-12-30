from conftest import stat_boxes


def test_home_page_loads(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Magic Collector - Home" in resp.get_data(as_text=True)


def test_home_combines_total_and_unique_cards_in_one_box(client, sample_data):
    stats = stat_boxes(client.get("/").get_data(as_text=True))
    # Pool: Ember 3+1, Steel 1, Tide 2 = 7 copies of 3 unique cards.
    assert stats["cards · 3 unique"] == "7"
    assert "Unique cards" not in stats
    assert "Collection cards" not in stats
