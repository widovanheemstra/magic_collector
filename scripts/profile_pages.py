#!/usr/bin/env python3
"""Time the main pages against a copy of a real database (ADR 0010: 200 ms per page).

Usage::

    uv run scripts/profile_pages.py [path/to/magic_collector.db] [--user local] [--budget-ms 200]

The database is copied to a temporary directory and upgraded there, so the
original is never written to. The app runs in local-single-user mode as
``--user`` (default ``local``) through the Flask test client: the times are
server time (handler plus template), without the network or the browser.
Each page is requested once to warm up and then timed as the best of three
runs. The exit code is 1 when any page is over the budget.
"""

import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path

from sqlalchemy import text

from magic_collector import create_app, db, migrate
from magic_collector.config import Settings

RUNS = 3


def _largest_deck(username: str) -> int | None:
    """The id of the user's deck with the most card rows (the slowest one to open)."""
    deck_id = db.get_session().scalar(
        text(
            "SELECT d.id FROM decks d JOIN users u ON u.id = d.owner_id "
            "LEFT JOIN deck_cards dc ON dc.deck_id = d.id WHERE u.username = :name "
            "GROUP BY d.id ORDER BY COUNT(dc.id) DESC, d.id LIMIT 1"
        ),
        {"name": username},
    )
    return int(deck_id) if deck_id is not None else None


def _pages(deck_id: int | None) -> list[str]:
    pages = [
        "/",
        "/search",
        "/search?card_text=flying&price_min=1",
        "/collection",
        "/collection/owned",
        "/decks",
        "/deck/new",
    ]
    if deck_id is not None:
        pages.append(f"/deck/{deck_id}")
    return pages


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("database", nargs="?", default="magic_collector.db")
    parser.add_argument("--user", default="local", help="username to sign in as")
    parser.add_argument("--budget-ms", type=float, default=200.0)
    args = parser.parse_args()

    source = Path(args.database)
    if not source.is_file():
        print(f"No database at {source}", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory(prefix="mc-profile-") as tmp:
        work = Path(tmp)
        db_path = work / "profile.db"
        shutil.copyfile(source, db_path)
        url = f"sqlite:///{db_path}"
        migrate.upgrade_database(url)
        settings = Settings(
            _env_file=None,
            database_url=url,
            auth_mode="local-single-user",
            local_username=args.user,
            secret_key="profile-pages-" + "x" * 32,
            instance_dir=str(work / "instance"),
            upload_dir=str(work / "uploads"),
            rate_limit_enabled=False,
        )
        app = create_app(settings)
        client = app.test_client()
        with app.app_context():
            deck_id = _largest_deck(args.user)

        over = 0
        print(f"{'page':45} {'status':>6} {'ms':>8} {'KB':>8}")
        for page in _pages(deck_id):
            client.get(page)  # warm-up: template compilation, first connection
            best = float("inf")
            for _ in range(RUNS):
                start = time.perf_counter()
                response = client.get(page)
                best = min(best, (time.perf_counter() - start) * 1000)
            flag = ""
            if best > args.budget_ms or response.status_code >= 400:
                over += 1
                flag = "  OVER BUDGET" if best > args.budget_ms else "  ERROR"
            size = len(response.data) / 1024
            print(f"{page:45} {response.status_code:>6} {best:>8.1f} {size:>8.1f}{flag}")

    if over:
        print(f"\n{over} page(s) over the {args.budget_ms:.0f} ms budget or failing.")
        return 1
    print(f"\nEvery page is within the {args.budget_ms:.0f} ms budget.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
