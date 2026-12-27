def test_search_finds_cards_by_name_or_text_via_sqlite(client, sample_data):
    resp = client.get('/search', query_string={'q': 'Ember'})
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Ember Bolt' in html
    # Elasticsearch is unreachable in tests: results must come from SQLite.
    assert '1 result · via SQLite' in html
