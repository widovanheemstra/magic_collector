import json


def test_add_to_collection_increments_quantity_in_my_collection(client, db, sample_data):
    card_id = sample_data.card_ids['ember']

    resp = client.post('/add_to_collection', json={'card_id': card_id, 'quantity': 2})

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload['success'] is True
    # Ember Bolt started with 3 non-foil copies; 2 more make 5.
    assert payload['non_foil_qty'] == 5

    # Database state: the copies landed in the single pool.
    row = db.execute(
        'SELECT quantity FROM user_collection WHERE card_id = ? AND is_foil = 0',
        (card_id,),
    ).fetchone()
    assert row['quantity'] == 5


def test_price_refresh_stops_with_a_clear_message_when_scryfall_rate_limits(
        client, seed, sample_data, monkeypatch):
    from magic_collector.integrations import scryfall as scryfall_client

    class Limited:
        status_code = 429
        headers = {}

    monkeypatch.setattr(scryfall_client.requests, 'request', lambda *a, **k: Limited())
    resp = client.post('/update_collection_prices')
    assert resp.status_code == 200
    events = [json.loads(line) for line in resp.get_data(as_text=True).splitlines()]
    done = events[-1]
    assert done['type'] == 'done' and done['success'] is False
    assert 'rate limiting' in done['error_details'][0]['reason']
    assert 'Traceback' not in resp.get_data(as_text=True)
