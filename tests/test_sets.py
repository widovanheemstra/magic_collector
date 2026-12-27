def test_sets_list_shows_every_seeded_set_newest_first(client, sample_data):
    resp = client.get('/sets')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Test Set' in html
    assert 'Other Set' in html
    # Historical list ordered by release date, newest first.
    assert html.index('Other Set') < html.index('Test Set')


def test_set_overview_lists_seeded_cards(client, sample_data):
    resp = client.get('/cards/tst')
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'Ember Bolt' in html
    assert 'Steel Guardian' in html


def test_unknown_set_redirects_to_sets_list(client):
    resp = client.get('/cards/nope')
    assert resp.status_code == 302
    assert resp.headers['Location'].endswith('/sets')
