"""``magic-collector`` command line entry point."""

import argparse
import logging
import sys
from pathlib import Path

from magic_collector import create_app
from magic_collector.config import Settings

logger = logging.getLogger(__name__)


def _require_current_database(settings: Settings) -> bool:
    from magic_collector import migrate

    if migrate.is_current(settings.database_url):
        return True
    print(
        f"The database {settings.database_path} is missing or behind this version.\n"
        "Run `magic-collector db upgrade` first.",
        file=sys.stderr,
    )
    return False


def _run(settings: Settings) -> int:
    if not _require_current_database(settings):
        return 1
    app = create_app(settings)
    app.run(debug=settings.debug, host=settings.host, port=settings.port)
    return 0


def _serve(settings: Settings, *, threads: int) -> int:
    """Serve the app with waitress, a production WSGI server (no debugger, no reloader)."""
    from waitress import serve

    if not _require_current_database(settings):
        return 1
    if settings.debug:
        print("Refusing to serve with DEBUG=true; use `magic-collector run` for development.")
        return 1
    app = create_app(settings)
    print(f"Serving Magic Collector on http://{settings.host}:{settings.port} (waitress)")
    serve(app, host=settings.host, port=settings.port, threads=threads)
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


def _load_bulk(settings: Settings, *, assume_yes: bool) -> int:
    from magic_collector import db
    from magic_collector.integrations.scryfall import ScryfallError
    from magic_collector.services import catalog_sync

    if not _require_current_database(settings):
        return 1
    if not assume_yes:
        print(
            "This downloads Scryfall's bulk file and loads ALL cards.\n"
            "It uses significant disk space and bandwidth."
        )
        if input("Continue? (y/N): ").strip().lower() not in ("y", "yes"):
            print("Cancelled.")
            return 0
    db.configure(settings)
    try:
        result = catalog_sync.load_bulk(on_progress=print)
    except ScryfallError as exc:
        print(f"Bulk load failed: {exc}", file=sys.stderr)
        return 1
    print(f"Done: {result.sets} sets, {result.cards} cards stored, {result.failed} cards failed.")
    return 0


def _backfill_a_prefix(settings: Settings) -> int:
    from magic_collector import db
    from magic_collector.integrations.scryfall import ScryfallError
    from magic_collector.services import a_prefix_backfill

    if not _require_current_database(settings):
        return 1
    db.configure(settings)
    try:
        result = a_prefix_backfill.backfill_a_prefix_cards()
    except ScryfallError as exc:
        print(f"Backfill stopped: {exc}", file=sys.stderr)
        return 1
    print(
        f"Backfilled {result['updated']} card(s): "
        f"{result['refetched']} refreshed from Scryfall, "
        f"{result['repaired']} repaired in place from stored data; "
        f"{len(result['failed'])} failed; "
        f"{result['deck_cards_updated']} legacy deck card name(s) normalized."
    )
    if result["failed"]:
        print("Failed ids:", ", ".join(result["failed"]))
    return 0


def _move_uploads(settings: Settings) -> int:
    from magic_collector import db
    from magic_collector.services import upload_move

    if not _require_current_database(settings):
        return 1
    db.configure(settings)
    static_root = str(Path(__file__).resolve().parent / "static")
    with db.unit_of_work() as session:
        report = upload_move.move_static_uploads(session, static_root, settings.upload_path)
    print(f"Moved {report.moved} upload(s) to {settings.upload_path}.")
    for item in report.refused:
        print(f"Not moved, tile image cleared: {item}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="magic-collector", description="Magic: The Gathering collection manager."
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser(
        "run", help="development server (Flask; host, port and debug come from Settings)"
    )
    serve_parser = sub.add_parser(
        "serve", help="production server (waitress; host and port come from Settings)"
    )
    serve_parser.add_argument("--threads", type=int, default=4, help="worker threads (default 4)")
    db_parser = sub.add_parser("db", help="database commands")
    db_sub = db_parser.add_subparsers(dest="db_command")
    db_sub.add_parser(
        "upgrade",
        help="create or upgrade the database schema (adopts a database that predates Alembic)",
    )
    bulk_parser = sub.add_parser(
        "load-bulk", help="load every set and card from Scryfall's bulk data file"
    )
    bulk_parser.add_argument("-y", "--yes", action="store_true", help="skip the confirmation")
    sub.add_parser("backfill-a-prefix", help='normalize stored "A-" Arena card names (idempotent)')
    sub.add_parser(
        "move-uploads",
        help="move tile uploads from static/ into UPLOAD_DIR and update their URLs (idempotent)",
    )
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "run":
        return _run(Settings())
    if args.command == "serve":
        return _serve(Settings(), threads=args.threads)
    if args.command == "load-bulk":
        return _load_bulk(Settings(), assume_yes=args.yes)
    if args.command == "backfill-a-prefix":
        return _backfill_a_prefix(Settings())
    if args.command == "move-uploads":
        return _move_uploads(Settings())
    if args.command == "db":
        if args.db_command == "upgrade":
            return _db_upgrade(Settings())
        db_parser.print_help()
    return 0
