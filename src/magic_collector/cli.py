"""``magic-collector`` command line entry point."""

import argparse
import logging
import sys

from magic_collector import create_app
from magic_collector.config import Settings

logger = logging.getLogger(__name__)


def _run(settings: Settings) -> int:
    from magic_collector import migrate

    if not migrate.is_current(settings.database_url):
        print(
            f"The database {settings.database_path} is missing or behind this version.\n"
            "Run `magic-collector db upgrade` first.",
            file=sys.stderr,
        )
        return 1
    app = create_app(settings)
    app.run(debug=settings.debug, host=settings.host, port=settings.port)
    return 0


def _db_upgrade(settings: Settings) -> int:
    from magic_collector import migrate

    try:
        outcome = migrate.upgrade_database(settings.database_url)
    except migrate.MigrationError as exc:
        print(f"Cannot upgrade: {exc}", file=sys.stderr)
        return 1
    if outcome == "adopted":
        print(
            f"Existing database adopted (no data changed): {settings.database_path} "
            f"is now at revision {migrate.head_revision()}."
        )
    else:
        print(f"Database {settings.database_path} is at revision {migrate.head_revision()}.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="magic-collector", description="Magic: The Gathering collection manager."
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("run", help="serve the web app (host, port and debug come from Settings)")
    db_parser = sub.add_parser("db", help="database commands")
    db_sub = db_parser.add_subparsers(dest="db_command")
    db_sub.add_parser(
        "upgrade",
        help="create or upgrade the database schema (adopts a database that predates Alembic)",
    )
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "run":
        return _run(Settings())
    if args.command == "db":
        if args.db_command == "upgrade":
            return _db_upgrade(Settings())
        db_parser.print_help()
    return 0
