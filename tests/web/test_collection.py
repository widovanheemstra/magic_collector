def test_collection_overview_shows_binders_and_totals(client, sample_data):
    resp = client.get('/collection')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'My Collection' in html
    assert 'Favorites' in html
    # Header stats across both binders: 3+1+1+2 copies, 3 distinct names.
    assert '7 cards · 3 unique' in html
