/* Regression tests for the SPA href resolver — the class of bug behind
 * ticket 02 (query-only links landing on Home instead of the current
 * page). Runs on Node's built-in test runner: `node --test tests/js`.
 * The pytest wrapper that keeps `uv run pytest` the single entry point is
 * tests/test_spa_js.py. */
import { readFileSync } from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const helperPath = fileURLToPath(new URL('../../src/magic_collector/static/js/spa-href.js', import.meta.url));
const sandbox = { URL };
vm.runInNewContext(readFileSync(helperPath, 'utf8'), sandbox);
const spaResolveHref = sandbox.spaResolveHref;

const origin = 'http://localhost:5001';
const setPage = { origin, pathname: '/cards/tst' };
const searchPage = { origin, pathname: '/search' };

test('query-only hrefs resolve against the current page, not the origin', () => {
    assert.equal(spaResolveHref('?owned=1', setPage), '/cards/tst?owned=1');
    assert.equal(spaResolveHref('?sort=name&owned=1', setPage), '/cards/tst?sort=name&owned=1');
});

test('search pagination keeps the path and every filter parameter', () => {
    assert.equal(
        spaResolveHref('?q=Ember&rarity=common&page=2', searchPage),
        '/search?q=Ember&rarity=common&page=2',
    );
});

test('query-only hrefs on the home page stay on home', () => {
    assert.equal(spaResolveHref('?owned=1', { origin, pathname: '/' }), '/?owned=1');
});

test('path hrefs keep resolving against the origin as before', () => {
    assert.equal(spaResolveHref('/decks', setPage), '/decks');
    assert.equal(spaResolveHref('/search?page=2', setPage), '/search?page=2');
    assert.equal(spaResolveHref('/deck/3#curve', setPage), '/deck/3#curve');
});

test('cross-origin hrefs are rejected so the browser handles them', () => {
    assert.equal(spaResolveHref('https://evil.example/x', setPage), null);
    assert.equal(spaResolveHref('//evil.example/x', setPage), null);
});
