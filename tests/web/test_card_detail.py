def test_card_detail_renders_seeded_card(client, sample_data):
    resp = client.get(f"/card/{sample_data.card_ids['ember']}")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Ember Bolt' in html
