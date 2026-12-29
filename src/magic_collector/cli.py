"""``magic-collector`` command line entry point."""
import argparse
import logging

from magic_collector import create_app
from magic_collector.config import Settings

logger = logging.getLogger(__name__)


def _run(settings: Settings) -> None:
    from magic_collector import legacy

    app = create_app(settings)
    legacy.init_db()
    app.run(debug=settings.debug, host=settings.host, port=settings.port)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog='magic-collector', description='Magic: The Gathering collection manager.')
    sub = parser.add_subparsers(dest='command')
    sub.add_parser('run', help='serve the web app (host, port and debug come from Settings)')
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0
    if args.command == 'run':
        _run(Settings())
    return 0
