/* The CSRF fetch helper adds the token to same-origin writes only. */
import { readFileSync } from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const helperPath = fileURLToPath(new URL('../../src/magic_collector/static/js/csrf.js', import.meta.url));
const sandbox = { URL, Headers };
vm.runInNewContext(readFileSync(helperPath, 'utf8'), sandbox);
const origin = 'http://localhost:5001';

test('same-origin writes need the token', () => {
    assert.equal(sandbox.csrfNeedsToken('POST', '/add_deck', origin), true);
    assert.equal(sandbox.csrfNeedsToken('delete', '/x', origin), true);
    assert.equal(sandbox.csrfNeedsToken('POST', origin + '/x', origin), true);
});

test('reads and cross-origin requests do not get the token', () => {
    assert.equal(sandbox.csrfNeedsToken('GET', '/api/card_names', origin), false);
    assert.equal(sandbox.csrfNeedsToken(undefined, '/x', origin), false);
    assert.equal(sandbox.csrfNeedsToken('POST', 'https://api.scryfall.com/cards', origin), false);
    assert.equal(sandbox.csrfNeedsToken('POST', '//evil.example/x', origin), false);
});

test('the header is added without dropping existing headers', () => {
    const init = { method: 'POST', headers: { 'Content-Type': 'application/json' } };
    const out = sandbox.csrfWithToken(init, 'tok');
    assert.equal(out.headers.get('X-CSRFToken'), 'tok');
    assert.equal(out.headers.get('Content-Type'), 'application/json');
    assert.equal(out.method, 'POST');
    assert.equal(init.headers['X-CSRFToken'], undefined);
});
