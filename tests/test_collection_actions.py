def test_add_to_collection_increments_quantity_in_my_collection(client, db, sample_data):
    card_id = sample_data.card_ids['ember']

    resp = client.post('/add_to_collection', json={'card_id': card_id, 'quantity': 2})

    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload['success'] is True
    # Ember Bolt started with 3 non-foil copies; 2 more make 5.
    assert payload['non_foil_qty'] == 5

    # Database state: the copies landed in My Collection.
    row = db.execute(
        'SELECT quantity FROM user_collection WHERE card_id = ? AND is_foil = 0 AND group_id = ?',
        (card_id, sample_data.my_collection_id),
    ).fetchone()
    assert row['quantity'] == 5
