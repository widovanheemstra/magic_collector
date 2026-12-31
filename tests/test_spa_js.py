"""Run the Node regression tests for the pure browser helpers.

Seam 2 of ticket 02 and the search-filters helper: pure helpers extracted from
base.html / search.html are tested with Node's built-in runner (zero npm
dependencies) so browser-side behavior is covered as behaviour, not markup.
Skipped when node is not installed.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

JS_TEST_DIR = Path(__file__).parent / "js"


def test_spa_href_resolver_regression_suite():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    proc = subprocess.run(
        # Glob form: this node build does not traverse a bare directory arg.
        [node, "--test", str(JS_TEST_DIR / "*.test.mjs")],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"


def test_deck_builder_helpers_suite():
    """The Svelte deck builder's pure TS helpers (ADR 0009); Node 22.18+ strips the types."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    version = subprocess.run([node, "--version"], capture_output=True, text=True).stdout
    major, minor = (int(part) for part in version.lstrip("v").split(".")[:2])
    if (major, minor) < (22, 18):
        pytest.skip(f"node {version.strip()} cannot strip TypeScript types (needs 22.18+, .nvmrc)")
    proc = subprocess.run(
        [node, "--test", str(JS_TEST_DIR / "deck-builder" / "*.test.ts")],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"
