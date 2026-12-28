/* Regression tests for the advanced-search filter helpers. Runs on Node's
 * built-in test runner via tests/test_spa_js.py. */
import { readFileSync } from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const helperPath = fileURLToPath(new URL('../../static/js/search-filters.js', import.meta.url));
const sandbox = {};
vm.runInNewContext(readFileSync(helperPath, 'utf8'), sandbox);
const mcSetOptionMatches = sandbox.mcSetOptionMatches;

test('empty set filter shows every set option', () => {
    assert.equal(mcSetOptionMatches('Test Set tst', ''), true);
    assert.equal(mcSetOptionMatches('Test Set tst', '   '), true);
});

test('set filter matches name or code case-insensitively', () => {
    assert.equal(mcSetOptionMatches('Test Set tst', 'test'), true);
    assert.equal(mcSetOptionMatches('Test Set tst', 'TST'), true);
    assert.equal(mcSetOptionMatches('Other Set xyz', 'other'), true);
});

test('set filter hides options that do not contain the typed text', () => {
    assert.equal(mcSetOptionMatches('Test Set tst', 'zzz'), false);
});