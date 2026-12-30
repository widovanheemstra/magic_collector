"""Magic Collector: collect, value and organise Magic: The Gathering cards."""

from flask import Flask

from magic_collector.config import Settings
from magic_collector.logging_config import configure_logging

__all__ = ["create_app", "Settings"]


def create_app(settings: Settings | None = None) -> Flask:
    """Build the Flask app. Tests pass their own ``Settings``; nothing reads
    the environment at import time."""
    import logging

    from magic_collector import db, migrate
    from magic_collector.web import auth, errors, headers, limits, security, static_versions

    settings = settings or Settings()
    configure_logging(settings.log_level)

    app = Flask(__name__)
    app.config["SETTINGS"] = settings
    security.init_app(app, settings)
    app.config["MAX_CONTENT_LENGTH"] = settings.max_upload_mb * 1024 * 1024
    headers.init_app(app, settings)
    limits.init_app(app, settings)
    errors.init_app(app)
    auth.init_app(app)
    static_versions.init_app(app)

    db.init_app(app, settings)
    if not migrate.is_current(settings.database_url):
        logging.getLogger(__name__).error(
            "The database %s is missing or behind this version. Run "
            "`magic-collector db upgrade` before using the app.",
            settings.database_path,
        )

    from magic_collector.web import filters
    from magic_collector.web.blueprints import (
        accounts,
        catalog,
        collection,
        decks,
        search,
        selection,
        site,
        uploads,
    )
    from magic_collector.web.blueprints import settings as settings_blueprint

    filters.register(app)
    for blueprint in (
        accounts.bp,
        settings_blueprint.bp,
        site.bp,
        catalog.bp,
        collection.bp,
        search.bp,
        selection.bp,
        decks.bp,
        uploads.bp,
    ):
        app.register_blueprint(blueprint)
    if settings.debug:
        # Design reference page; not part of the public app.
        app.add_url_rule("/theme-demo", "view_theme_demo", site.view_theme_demo)
    return app
