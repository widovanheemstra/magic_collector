"""Versioned static URLs: ``url_for('static', ...)`` adds ``?v=<file mtime>``.

The service worker answers ``/static/`` requests from its cache first, and the
SPA router keeps the stylesheet of the first full page load. Without a version
in the URL a changed CSS or JS file is not seen until a later reload. With it,
a changed file has a new URL, so the browser and the service worker fetch it.
"""

from pathlib import Path
from typing import Any

from flask import Flask, current_app


def _add_version(endpoint: str, values: dict[str, Any]) -> None:
    if endpoint != "static" or "v" in values or "filename" not in values:
        return
    folder = current_app.static_folder
    if not folder:
        return
    path = Path(folder) / str(values["filename"])
    try:
        values["v"] = int(path.stat().st_mtime)
    except OSError:
        return  # a missing file keeps its plain URL (and answers 404)


def init_app(app: Flask) -> None:
    """Version every static URL the templates build."""
    app.url_defaults(_add_version)
