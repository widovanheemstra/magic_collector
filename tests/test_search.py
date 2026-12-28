def test_search_finds_cards_by_name_or_text_via_sqlite(client, sample_data):
    resp = client.get('/search', query_string={'q': 'Ember'})
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Ember Bolt' in html
    # Elasticsearch is unreachable in tests: results must come from SQLite.
    assert '1 result · via SQLite' in html


def test_search_pagination_keeps_every_filter_parameter(client, seed, sample_data):
    # Pagination only renders past 60 results: seed 61 owned red common cards
    # matching every active filter. Numeric prices so the SQLite price range
    # filter matches (the app's stored prices are JSON strings).
    for i in range(61):
        card_id = seed.card(
            f'Ember Filler {i:02d}', set_code='tst', collector_number=str(i + 10),
            rarity='common', cmc=1, colors=['R'], color_identity=['R'],
            prices={'usd': 0.25, 'eur': 0.20},
        )
        seed.quantity(card_id, 1)

    resp = client.get('/search', query_string={
        'q': 'Ember', 'rarity': 'common', 'colors': 'R', 'cmc': '1',
        'price_min': '0.01', 'price_max': '99', 'owned': '1',
    })

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    # Query-only href carrying every active filter, in filters_qs order (Jinja
    # escapes & in expression output; browsers decode it back). spa-href.js
    # resolves it against /search so the user stays on the search page.
    assert ('href="?q=Ember&amp;rarity=common&amp;colors=R&amp;cmc=1'
            '&amp;price_min=0.01&amp;price_max=99&amp;owned=1&amp;page=2"') in html
