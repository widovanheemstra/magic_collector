"""Magic Collector: collect, value and organise Magic: The Gathering cards."""

from flask import Flask

from magic_collector.config import Settings
from magic_collector.logging_config import configure_logging

__all__ = ["create_app", "Settings"]


def create_app(settings: Settings | None = None) -> Flask:
    """Build the Flask app. Tests pass their own ``Settings``; nothing reads
    the environment at import time."""
    import logging
    import secrets

    from magic_collector import db, legacy, migrate

    settings = settings or Settings()
    configure_logging(settings.log_level)

    app = Flask(__name__)
    app.config["SETTINGS"] = settings
    app.secret_key = settings.secret_key or secrets.token_hex(32)

    db.init_app(app, settings)
    if not migrate.is_current(settings.database_url):
        logging.getLogger(__name__).error(
            "The database %s is missing or behind this version. Run "
            "`magic-collector db upgrade` before using the app.",
            settings.database_path,
        )

    from magic_collector.web.blueprints import catalog as catalog_blueprint
    from magic_collector.web.blueprints import collection as collection_blueprint
    from magic_collector.web.blueprints import settings as settings_blueprint

    app.register_blueprint(settings_blueprint.bp)
    app.register_blueprint(catalog_blueprint.bp)
    app.register_blueprint(collection_blueprint.bp)
    legacy.configure(settings)
    legacy.routes.install(app)
    if settings.debug:
        # Design reference page; not part of the public app.
        app.add_url_rule("/theme-demo", "view_theme_demo", legacy.view_theme_demo)
    return app
