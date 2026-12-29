"""Ticket 02: prices are refreshed at most once per 24 hours per card."""
import json
from datetime import datetime, timedelta, timezone

import pytest

from magic_collector.integrations import scryfall as scryfall_client


def _ago(hours):
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


class _Response:
    status_code = 200
    headers = {}

    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


@pytest.fixture
def transport(monkeypatch):
    """Fake Scryfall: answers /cards/collection and /cards/<id> with new prices."""
    calls = []

    def card_payload(card_id, name='Ember Bolt'):
        return {
            'id': card_id, 'name': name, 'set': 'tst', 'set_name': 'Test Set',
            'prices': {'usd': '9.99'}, 'legalities': {'modern': 'legal'},
            'oracle_text': 'Updated text.',
        }

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        if url.endswith('/cards/collection'):
            ids = [i['id'] for i in kwargs['json']['identifiers']]
            return _Response({'data': [card_payload(i) for i in ids], 'not_found': []})
        return _Response(card_payload(url.rsplit('/', 1)[-1]))

    monkeypatch.setattr(scryfall_client.requests, 'request', fake_request)
    return calls


def _run_update(client):
    resp = client.post('/update_collection_prices')
    assert resp.status_code == 200
    return [json.loads(line) for line in resp.get_data(as_text=True).splitlines()]


def _stamp(db, card_id, value):
    db.execute('UPDATE cards SET prices_updated_at = ? WHERE id = ?', (value, card_id))
    db.commit()


def test_update_with_only_fresh_cards_makes_no_call_and_says_when_next(
        client, db, sample_data, transport):
    for card_id in sample_data.card_ids.values():
        _stamp(db, card_id, _ago(2))

    done = _run_update(client)[-1]

    assert transport == []
    assert done['type'] == 'done'
    assert done['message'].startswith('Prices are up to date. Next refresh possible after ')
    assert done['skipped'] == 3
    assert done['updated'] == 0


def test_update_refreshes_stale_cards_and_skips_fresh_ones(
        client, db, sample_data, transport):
    ember, tide, steel = (sample_data.card_ids[k] for k in ('ember', 'tide', 'steel'))
    _stamp(db, ember, _ago(30))
    _stamp(db, tide, _ago(1))
    # steel has never been refreshed (NULL) and counts as stale.

    done = _run_update(client)[-1]

    requested = [i['id'] for _, _, kw in transport for i in kw['json']['identifiers']]
    assert sorted(requested) == sorted([ember, steel])
    assert done['updated'] == 2
    assert done['skipped'] == 1
    rows = {r['id']: r for r in db.execute(
        'SELECT id, prices, prices_updated_at FROM cards')}
    assert json.loads(rows[ember]['prices']) == {'usd': '9.99'}
    assert json.loads(rows[tide]['prices'])['usd'] == '1.50'
    assert rows[ember]['prices_updated_at'] > _ago(1)


def test_second_update_within_24_hours_makes_no_scryfall_call(
        client, sample_data, transport):
    first = _run_update(client)[-1]
    calls_after_first = len(transport)
    assert first['updated'] == 3 and calls_after_first >= 1

    second = _run_update(client)[-1]

    assert len(transport) == calls_after_first
    assert second['message'].startswith('Prices are up to date.')


def test_single_card_refresh_keeps_fresh_prices_but_updates_other_data(
        client, db, sample_data, transport):
    ember = sample_data.card_ids['ember']
    _stamp(db, ember, _ago(2))

    resp = client.get(f'/refresh_card/{ember}')

    assert resp.status_code == 200
    row = db.execute('SELECT prices, oracle_text FROM cards WHERE id = ?', (ember,)).fetchone()
    assert row['oracle_text'] == 'Updated text.'
    assert json.loads(row['prices'])['usd'] == '0.25'


def test_single_card_refresh_updates_stale_prices(client, db, sample_data, transport):
    ember = sample_data.card_ids['ember']
    _stamp(db, ember, _ago(30))

    assert client.get(f'/refresh_card/{ember}').status_code == 200

    row = db.execute('SELECT prices, prices_updated_at FROM cards WHERE id = ?', (ember,)).fetchone()
    assert json.loads(row['prices']) == {'usd': '9.99'}
    assert row['prices_updated_at'] > _ago(1)


def test_set_sync_does_not_overwrite_fresh_prices(client, db, sample_data, monkeypatch):
    from magic_collector import legacy as app_module
    ember = sample_data.card_ids['ember']
    _stamp(db, ember, _ago(2))
    monkeypatch.setattr(app_module, 'get_cards_by_set', lambda code: [{
        'id': ember, 'name': 'Ember Bolt', 'set': 'tst', 'set_name': 'Test Set',
        'prices': {'usd': '9.99'}, 'collector_number': '1',
    }])

    assert client.post('/fetch_cards/tst').get_json()['success'] is True

    row = db.execute('SELECT prices FROM cards WHERE id = ?', (ember,)).fetchone()
    assert json.loads(row['prices'])['usd'] == '0.25'


def test_partial_update_tells_the_user_why_cards_were_skipped(
        client, db, sample_data, transport):
    _stamp(db, sample_data.card_ids['tide'], _ago(1))

    done = _run_update(client)[-1]

    assert '1 cards skipped' in done['message']
    assert 'at most once per 24 hours' in done['message']


def test_all_fresh_message_states_the_24_hour_rule(client, db, sample_data, transport):
    for card_id in sample_data.card_ids.values():
        _stamp(db, card_id, _ago(2))

    done = _run_update(client)[-1]

    assert 'at most once per 24 hours' in done['message']


def test_single_card_refresh_says_when_prices_were_skipped(
        client, db, sample_data, transport):
    ember = sample_data.card_ids['ember']
    _stamp(db, ember, _ago(2))

    body = client.get(f'/refresh_card/{ember}').get_data(as_text=True)

    assert 'prices were skipped' in body
    assert 'at most once per 24 hours' in body


def test_single_card_refresh_of_stale_card_has_no_skip_note(
        client, db, sample_data, transport):
    ember = sample_data.card_ids['ember']
    _stamp(db, ember, _ago(30))

    body = client.get(f'/refresh_card/{ember}').get_data(as_text=True)

    assert 'skipped' not in body


def test_bulk_loader_stamps_new_cards_and_keeps_fresh_prices(
        client, db, seed, monkeypatch):
    import load_bulk_cards
    from magic_collector import legacy as app_module
    monkeypatch.setattr(load_bulk_cards, 'DATABASE', app_module.DATABASE)
    payload = {'id': 'bulk-1', 'name': 'Bulk Card', 'set': 'tst', 'set_name': 'Test Set',
               'prices': {'usd': '1.00'}}

    assert load_bulk_cards.store_cards([payload]) == (1, 0)
    first = db.execute(
        'SELECT prices_updated_at FROM cards WHERE id = ?', ('bulk-1',)).fetchone()[0]
    assert first and first > _ago(1)

    payload['prices'] = {'usd': '5.00'}
    load_bulk_cards.store_cards([payload])
    row = db.execute('SELECT prices, prices_updated_at FROM cards WHERE id = ?', ('bulk-1',)).fetchone()
    assert json.loads(row['prices']) == {'usd': '1.00'}
    assert row['prices_updated_at'] == first


def test_init_db_adds_prices_updated_at_to_an_existing_database(db):
    from magic_collector import legacy as app_module
    db.execute('ALTER TABLE cards DROP COLUMN prices_updated_at')
    db.commit()

    app_module.init_db()

    columns = [r['name'] for r in db.execute('PRAGMA table_info(cards)')]
    assert 'prices_updated_at' in columns
