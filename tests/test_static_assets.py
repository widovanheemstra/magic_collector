import re


def _css_rule(css, selector):
    """The first rule body written for `selector`, or '' if absent."""
    match = re.search(re.escape(selector) + r'\s*\{[^}]*\}', css)
    return match.group(0) if match else ''


def test_clickable_set_rows_show_pointer_cursor(client):
    resp = client.get('/static/css/app.css')
    assert resp.status_code == 200
    css = resp.get_data(as_text=True)
    assert 'cursor: pointer' in _css_rule(css, '.set-tile')


def test_card_tiles_show_pointer_cursor(client):
    resp = client.get('/static/css/app.css')
    assert resp.status_code == 200
    css = resp.get_data(as_text=True)
    assert 'cursor: pointer' in _css_rule(css, '.mc-card-tile')
