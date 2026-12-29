"""Ticket 25: templates carry no inline JavaScript, so a strict CSP can forbid it."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2] / "src/magic_collector"
TEMPLATES = sorted((ROOT / "templates").glob("*.html"))


@pytest.mark.parametrize("path", TEMPLATES, ids=lambda p: p.name)
def test_no_inline_script_blocks_or_handlers(path):
    html = path.read_text()
    for tag in re.findall(r"<script\b[^>]*>", html):
        assert "src=" in tag or 'type="application/json"' in tag, f"inline script: {tag}"
    assert not re.search(r"\son[a-z]+\s*=", html), "inline event handler"
    assert "javascript:" not in html


def test_every_referenced_script_exists():
    for path in TEMPLATES:
        for name in re.findall(r"filename='(js/[^']+\.js)'", path.read_text()):
            assert (ROOT / "static" / name).is_file(), f"{path.name}: {name}"


def test_page_data_blocks_are_json_encoded():
    # Data for scripts must go through |tojson (escapes <, >, & and quotes).
    for path in TEMPLATES:
        for block in re.findall(
            r'<script type="application/json"[^>]*>(.*?)</script>', path.read_text(), re.S
        ):
            assert "|tojson" in block, path.name
