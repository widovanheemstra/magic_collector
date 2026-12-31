"""Type-check the browser scripts in static/js with tsc (strict, JSDoc types).

The browser receives the same files: tsc only checks them (``--noEmit``). The
configs are ``tsconfig.json`` (page and shared scripts, DOM types) and
``tsconfig.sw.json`` (the service worker, WebWorker types). CI runs the same
check with ``npm run typecheck``. Skipped when node or the pinned TypeScript
(``npm ci``) is not installed.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TSC = ROOT / "node_modules" / "typescript" / "bin" / "tsc"


@pytest.mark.parametrize("config", ["tsconfig.json", "tsconfig.sw.json"])
def test_static_js_type_checks(config):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    if not TSC.exists():
        pytest.skip("TypeScript is not installed (run `npm ci`)")
    proc = subprocess.run(  # noqa: S603 - fixed arguments, no user input
        [node, str(TSC), "--noEmit", "-p", str(ROOT / config)],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"


SVELTE_CHECK = ROOT / "node_modules" / "svelte-check" / "bin" / "svelte-check"


def test_deck_builder_type_checks():
    """The Svelte deck builder and its tests (frontend/deck-builder, ADR 0009)."""
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    if not SVELTE_CHECK.exists():
        pytest.skip("svelte-check is not installed (run `npm ci`)")
    proc = subprocess.run(  # noqa: S603 - fixed arguments, no user input
        [
            node,
            str(SVELTE_CHECK),
            "--tsconfig",
            str(ROOT / "frontend" / "deck-builder" / "tsconfig.json"),
            "--fail-on-warnings",
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"
