def test_search_finds_cards_by_name_or_text_via_sqlite(client, sample_data):
    resp = client.get('/search', query_string={'q': 'Ember'})
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Ember Bolt' in html
    # Elasticsearch is unreachable in tests: results must come from SQLite.
    assert '1 result · via SQLite' in html


def test_search_pagination_keeps_every_filter_parameter(client, seed, sample_data):
    # Pagination only renders past 60 results: seed 61 owned red common cards
    # matching every active filter.
    for i in range(61):
        card_id = seed.card(
            f'Ember Filler {i:02d}', set_code='tst', collector_number=str(i + 10),
            rarity='common', cmc=1, colors=['R'], color_identity=['R'],
            prices={'usd': '0.25', 'eur': '0.20'},
        )
        seed.quantity(card_id, 1)

    resp = client.get('/search', query_string={
        'q': 'Ember', 'set': 'tst', 'rarity': 'common', 'colors': 'R', 'cmc': '1',
        'price_min': '0.01', 'price_max': '99', 'owned': '1',
    })

    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    # Query-only href carrying every active filter, in filters_qs order (Jinja
    # escapes & in expression output; browsers decode it back). spa-href.js
    # resolves it against /search so the user stays on the search page.
    assert ('href="?q=Ember&amp;set=tst&amp;rarity=common&amp;colors=R&amp;cmc=1'
            '&amp;price_min=0.01&amp;price_max=99&amp;owned=1&amp;page=2"') in html


def test_search_set_filter_matches_cards_in_that_set(client, sample_data):
    html = client.get('/search', query_string={'set': 'tst'}).get_data(as_text=True)
    assert 'Ember Bolt' in html
    assert 'Steel Guardian' in html
    assert 'Tide Caller' not in html
    assert '2 results · via SQLite' in html


def test_search_price_range_filters_on_stored_string_prices(client, sample_data):
    # sample_data: Ember Bolt $0.25, Tide Caller $1.50, Steel Guardian $3.00.
    cheap = client.get('/search', query_string={'price_max': '0.30'}).get_data(as_text=True)
    assert 'Ember Bolt' in cheap
    assert 'Tide Caller' not in cheap
    assert 'Steel Guardian' not in cheap
    assert '1 result · via SQLite' in cheap

    mid = client.get('/search', query_string={
        'price_min': '1.00', 'price_max': '2.00',
    }).get_data(as_text=True)
    assert 'Tide Caller' in mid
    assert 'Ember Bolt' not in mid
    assert 'Steel Guardian' not in mid
    assert '1 result · via SQLite' in mid
