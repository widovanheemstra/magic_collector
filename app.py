"""Compatibility shim: ``uv run app.py`` and ``from app import ...`` keep working.

The code lives in the ``magic_collector`` package (``src/``).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from magic_collector import create_app  # noqa: E402
from magic_collector.cli import main  # noqa: E402
from magic_collector.services.a_prefix_backfill import backfill_a_prefix_cards  # noqa: E402,F401

app = create_app()

if __name__ == "__main__":
    raise SystemExit(main(["run"]))
