"""Run the Node regression tests for the SPA href resolver.

Seam 2 of ticket 02 (confirmed with the maintainer): the pure href
resolution extracted from the base.html click router is tested with
Node's built-in runner (zero npm dependencies) so the query-only-link
bug class is covered as behaviour, not as markup. Skipped when node is
not installed.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

JS_TEST_DIR = Path(__file__).parent / 'js'


def test_spa_href_resolver_regression_suite():
    node = shutil.which('node')
    if not node:
        pytest.skip('node is not installed')
    proc = subprocess.run(
        # Glob form: this node build does not traverse a bare directory arg.
        [node, '--test', str(JS_TEST_DIR / '*.test.mjs')],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, f'{proc.stdout}\n{proc.stderr}'
