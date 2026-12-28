import re

import pytest


@pytest.fixture
def app_css(client):
    resp = client.get('/static/css/app.css')
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def _css_rule(css, selector):
    """The first rule written for `selector`, or '' if absent."""
    match = re.search(re.escape(selector) + r'\s*\{[^}]*\}', css)
    return match.group(0) if match else ''


def test_clickable_set_rows_show_pointer_cursor(app_css):
    assert 'cursor: pointer' in _css_rule(app_css, '.set-tile')


def test_card_tiles_show_pointer_cursor(app_css):
    assert 'cursor: pointer' in _css_rule(app_css, '.mc-card-tile')


def test_spa_router_loads_and_uses_the_shared_href_resolver(client):
    html = client.get('/').get_data(as_text=True)
    assert '<script src="/static/js/spa-href.js"></script>' in html
    assert 'window.spaResolveHref(href, window.location)' in html