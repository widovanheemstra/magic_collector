def test_search_finds_cards_by_name_or_text_via_sqlite(client, sample_data):
    resp = client.get('/search', query_string={'q': 'Ember'})
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Ember Bolt' in html
    # Elasticsearch is unreachable in tests: results must come from SQLite.
    assert '1 result · via SQLite' in html


def test_search_pagination_keeps_every_filter_parameter(client, seed, sample_data):
    # Pagination only renders past one page: 61 matches for q=Ember.
    for i in range(61):
        seed.card(f'Ember Filler {i:02d}', set_code='tst', collector_number=str(i + 10))

    resp = client.get('/search', query_string={'q': 'Ember', 'rarity': 'common'})

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    # Query-only href carrying all active filters (Jinja escapes the & in
    # expression output; browsers decode it back); spa-href.js resolves it
    # against /search so the user stays on the search page.
    assert 'href="?q=Ember&amp;rarity=common&amp;page=2"' in html
