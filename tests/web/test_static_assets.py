import re

import pytest
from conftest import script_tag, with_scripts


@pytest.fixture
def app_css(client):
    resp = client.get("/static/css/app.css")
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def _css_rule(css, selector):
    """The first rule written for `selector`, or '' if absent."""
    match = re.search(re.escape(selector) + r"\s*\{[^}]*\}", css)
    return match.group(0) if match else ""


def test_clickable_set_rows_show_pointer_cursor(app_css):
    assert "cursor: pointer" in _css_rule(app_css, ".set-tile")


def test_card_tiles_show_pointer_cursor(app_css):
    assert "cursor: pointer" in _css_rule(app_css, ".mc-card-tile")


def test_spa_router_loads_and_uses_the_shared_href_resolver(client):
    html = with_scripts(client, "/")
    assert script_tag("spa-href.js") in html
    assert "window.spaResolveHref(href, window.location)" in html


def test_color_pips_show_a_clear_selected_state(app_css):
    assert ".mc-color-picker .mc-check input:checked + .mc-mana" in app_css
    assert ".mc-color-picker .mc-check:has(input:checked)" in app_css
    selected = _css_rule(app_css, ".mc-color-picker .mc-check:has(input:checked)")
    assert "border-color" in selected and "background" in selected


def test_search_filters_script_is_loaded(client):
    html = client.get("/").get_data(as_text=True)
    assert script_tag("search-filters.js") in html


def test_set_picker_options_are_an_overlay_shown_on_focus(app_css):
    options = _css_rule(app_css, ".mc-set-options")
    assert "display: none" in options
    assert "position: absolute" in options
    focus = _css_rule(app_css, ".mc-set-picker:focus-within .mc-set-options")
    assert "display: flex" in focus


def test_owned_checkbox_stacks_above_the_set_picker_and_switch_stacks_under_pips(app_css):
    assert "flex-direction: column" in _css_rule(app_css, ".mc-set-owned-group")
    assert "flex-direction: column" in _css_rule(app_css, ".mc-color-group")


def test_search_fields_use_the_general_search_box_styling(app_css):
    fields = _css_rule(app_css, ".mc-search-fields .mc-input")
    assert "padding: 8px 12px" in fields
    assert "font-size: 15px" in fields
    assert "border: 1px solid var(--ln)" in fields
    actions = _css_rule(app_css, ".mc-search-actions")
    assert "justify-content: flex-end" in actions


def test_set_picker_is_wider_and_renders_tags(app_css):
    picker = _css_rule(app_css, ".mc-set-picker")
    assert "width: 440px" in picker
    tags = _css_rule(app_css, ".mc-set-tags")
    assert "display: flex" in tags and "flex-wrap: wrap" in tags


def test_advanced_search_js_is_loaded_globally(client):
    html = client.get("/").get_data(as_text=True)
    assert script_tag("advanced-search.js") in html


def test_advanced_search_tiles_form_a_grid_and_keep_card_aspect_ratio(app_css):
    assert "\n.mc-adv-results {" in app_css
    results = _css_rule(app_css, ".mc-adv-results")
    assert "display: grid" in results
    assert "grid-template-columns: repeat(auto-fill, 222px)" in results
    image = _css_rule(app_css, ".mc-adv-card-img")
    assert "aspect-ratio: 488 / 680" in image
    assert "width: 200px" in image


def test_static_urls_carry_the_file_version(client):
    """A changed CSS or JS file gets a new URL, so no cache serves the old one."""
    import os
    import re

    from conftest import _APP

    html = client.get("/").get_data(as_text=True)
    match = re.search(r'href="/static/css/app\.css\?v=(\d+)"', html)
    assert match
    css = os.path.join(_APP.static_folder, "css", "app.css")
    assert int(match.group(1)) == int(os.stat(css).st_mtime)
    assert re.search(r'src="/static/js/core\.js\?v=\d+"', html)


def test_service_worker_drops_old_versions_and_falls_back_offline(anon_client):
    source = anon_client.get("/sw.js").get_data(as_text=True)
    assert "dropOtherVersions(cache, url)" in source
    assert "ignoreSearch: true" in source
