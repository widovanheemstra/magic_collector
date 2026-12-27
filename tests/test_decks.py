def test_deck_view_renders_seeded_deck(client, sample_data):
    resp = client.get(f'/deck/{sample_data.deck_id}')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Test Burn' in html
    # Every deck card name exists in the cards table, so nothing is missing.
    assert 'All cards owned' in html


def test_deck_view_unknown_deck_returns_404(client):
    resp = client.get('/deck/99999')
    assert resp.status_code == 404
    assert 'Deck not found' in resp.get_data(as_text=True)


def test_decks_list_shows_seeded_deck(client, sample_data):
    resp = client.get('/decks')
    assert resp.status_code == 200
    assert 'Test Burn' in resp.get_data(as_text=True)
