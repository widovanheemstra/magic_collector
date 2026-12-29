def test_home_page_loads(client):
    resp = client.get("/")
    assert resp.status_code == 200
    assert "Magic Collector - Home" in resp.get_data(as_text=True)
