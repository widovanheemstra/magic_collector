"""Run Alembic from code: ``magic-collector db upgrade`` and the startup check."""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from magic_collector import db
from magic_collector.schema import metadata

logger = logging.getLogger(__name__)

BASELINE = "0001_baseline"
# Columns later revisions add; an old database need not have them to be adopted.
# Added by revisions after the baseline: an old database lacks them and is still adoptable.
POST_BASELINE_COLUMNS = {
    ("collection_groups", "image_card_id"),
    ("user_collection", "owner_id"),
    ("collection_groups", "owner_id"),
    ("decks", "owner_id"),
    ("settings", "owner_id"),
    ("deck_cards", "is_commander"),
}
POST_BASELINE_TABLES = {"users"}
MIGRATIONS_DIR = Path(__file__).parent / "migrations"


class MigrationError(Exception):
    """The database cannot be upgraded; the message says what to do."""


def _config(database_url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


def head_revision() -> str:
    head = ScriptDirectory(str(MIGRATIONS_DIR)).get_current_head()
    assert head is not None  # noqa: S101 - the baseline revision always exists
    return head


def is_current(database_url: str) -> bool:
    return db.schema_revision(db.engine_for(database_url)) == head_revision()


def _check_adoptable(engine) -> None:
    """An old database may be stamped as the baseline only if it already has
    the baseline schema; otherwise stamping would hide missing columns."""
    inspector = inspect(engine)
    existing = set(inspector.get_table_names())
    problems = []
    for table in metadata.sorted_tables:
        if table.name not in existing:
            if table.name in POST_BASELINE_TABLES:
                continue
            problems.append(f"missing table {table.name}")
            continue
        have = {c["name"] for c in inspector.get_columns(table.name)}
        problems += [
            f"missing column {table.name}.{c.name}"
            for c in table.columns
            if c.name not in have and (table.name, c.name) not in POST_BASELINE_COLUMNS
        ]
    if "user_collection" in existing and "group_id" in {
        c["name"] for c in inspector.get_columns("user_collection")
    }:
        problems.append("user_collection still has the old grouped layout")
    if problems:
        raise MigrationError(
            "This database predates the baseline schema (" + "; ".join(problems) + "). "
            "Start the previous release once (it migrates on startup), then run "
            "`magic-collector db upgrade` again."
        )


def upgrade_database(database_url: str) -> str:
    """Bring the database to the latest revision.

    * has ``alembic_version``: upgrade to head;
    * has the old tables but no ``alembic_version``: stamp the baseline (no
      data change), then upgrade to head;
    * empty: ``upgrade head``.

    Returns what it did: ``'upgraded'`` or ``'adopted'``.
    """
    engine = db.engine_for(database_url)
    tables = set(inspect(engine).get_table_names())
    config = _config(database_url)
    adopted = False
    if "alembic_version" not in tables and tables:
        _check_adoptable(engine)
        command.stamp(config, BASELINE)
        adopted = True
        logger.info("existing database adopted: stamped %s without changing data", BASELINE)
    command.upgrade(config, "head")
    return "adopted" if adopted else "upgraded"
