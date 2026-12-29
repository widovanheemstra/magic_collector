"""Magic Collector: collect, value and organise Magic: The Gathering cards."""
from flask import Flask

from magic_collector.config import Settings
from magic_collector.logging_config import configure_logging

__all__ = ['create_app', 'Settings']


def create_app(settings: Settings | None = None) -> Flask:
    """Build the Flask app. Tests pass their own ``Settings``; nothing reads
    the environment at import time."""
    import secrets

    from magic_collector import legacy

    settings = settings or Settings()
    configure_logging(settings.log_level)

    app = Flask(__name__)
    app.config['SETTINGS'] = settings
    app.secret_key = settings.secret_key or secrets.token_hex(32)

    legacy.configure(settings)
    legacy.routes.install(app)
    return app
