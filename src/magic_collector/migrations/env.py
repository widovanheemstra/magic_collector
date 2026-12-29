"""Alembic environment: the database URL comes from Settings (or the caller)."""
from alembic import context

from magic_collector import db
from magic_collector.config import Settings
from magic_collector.schema import metadata


def _url() -> str:
    return context.config.get_main_option('sqlalchemy.url') or Settings().database_url


def run() -> None:
    engine = db.engine_for(_url())
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=metadata,
                          render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise SystemExit('offline mode is not supported; run against a database')
run()
