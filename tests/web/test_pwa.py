"""Installable app (ticket 27): manifest, service worker and offline page."""

import json

from conftest import TEST_USERNAME


def test_manifest_is_complete_and_its_icons_exist(anon_client):
    manifest = json.loads(anon_client.get("/static/site.webmanifest").get_data(as_text=True))
    for key in ("name", "short_name", "start_url", "scope", "theme_color", "background_color"):
        assert manifest[key]
    assert manifest["display"] == "standalone"
    sizes = {(icon["sizes"], icon["purpose"]) for icon in manifest["icons"]}
    assert {("192x192", "any"), ("512x512", "any"), ("512x512", "maskable")} <= sizes
    for icon in manifest["icons"]:
        response = anon_client.get(icon["src"])
        assert response.status_code == 200, icon["src"]
        assert response.mimetype == "image/png"


def test_pages_link_the_manifest_and_theme_colours(client):
    page = client.get("/sets").get_data(as_text=True)
    assert 'rel="manifest"' in page
    assert page.count('name="theme-color"') == 2  # light and dark
    assert "viewport-fit=cover" in page


def test_service_worker_is_served_from_the_root_with_the_app_version(anon_client):
    response = anon_client.get("/sw.js")
    assert response.status_code == 200
    assert response.mimetype == "text/javascript"
    assert response.headers["Cache-Control"] == "no-cache"
    source = response.get_data(as_text=True)
    assert "__VERSION__" not in source and "mc-shell-" in source


def test_service_worker_caches_only_the_shell(anon_client):
    source = anon_client.get("/sw.js").get_data(as_text=True)
    # Writes and other sites are never handled; pages are fetched, never stored.
    assert "request.method !== 'GET'" in source
    assert "url.origin !== self.location.origin" in source
    assert "/static/" in source and "'/offline'" in source
    navigate = source.split("request.mode === 'navigate'")[1].split("return;")[0]
    assert "cache.put" not in navigate
    shell = source.split("var SHELL = [")[1].split("];")[0]
    assert "/api/" not in shell and "/uploads/" not in shell and "'/'" not in shell


def test_the_offline_page_is_public_and_holds_no_personal_data(client):
    page = client.get("/offline").get_data(as_text=True)
    assert "You are offline" in page
    assert TEST_USERNAME not in page and "csrf-token" not in page
    assert "Fan Content Policy" in page and "Not approved/endorsed by Wizards" in page


def test_core_script_registers_the_service_worker(anon_client):
    source = anon_client.get("/static/js/core.js").get_data(as_text=True)
    assert "navigator.serviceWorker.register('/sw.js'" in source


def test_phone_rules_beat_the_fixed_grid_columns(anon_client):
    css = anon_client.get("/static/css/app.css").get_data(as_text=True)
    fixed = css.index('.mc-grid-cards[data-cols="6"]')
    phones = css.index("Phones (ticket 27)")
    assert phones > fixed  # later in the file, so the phone column counts win
    assert "@media (pointer: coarse)" in css[phones:] and "min-height: 44px" in css[phones:]


def test_phone_footer_sits_directly_on_the_tab_bar(anon_client):
    css = anon_client.get("/static/css/app.css").get_data(as_text=True)
    assert "bottom: var(--mc-tabbar-h)" in css  # footer
    assert "height: var(--mc-tabbar-h)" in css  # tab bar
    assert "bottom: 66px" not in css and "bottom: calc(66px" not in css


def test_card_metadata_stacks_as_a_list_on_phones(anon_client):
    css = anon_client.get("/static/css/app.css").get_data(as_text=True)
    phone = css[css.index("the metadata becomes a list") :]
    assert ".mc-meta-grid { grid-template-columns: 1fr; }" in phone[:400]
