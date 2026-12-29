"""The /theme-demo design page exists only in debug mode (ticket 10)."""

from conftest import DATABASE

from magic_collector import Settings, create_app


def _client(debug):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{DATABASE}",
        secret_key="test-secret",
        debug=debug,
    )
    app = create_app(settings)
    app.config["TESTING"] = True
    return app.test_client()


def test_theme_demo_is_not_served_without_debug():
    assert _client(debug=False).get("/theme-demo").status_code == 404


def test_theme_demo_is_served_in_debug_mode():
    assert _client(debug=True).get("/theme-demo").status_code == 200
