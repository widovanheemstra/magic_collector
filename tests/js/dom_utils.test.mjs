/* Pure helpers shared by the page scripts (static/js/dom-utils.js). */
import { readFileSync } from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';

const helperPath = fileURLToPath(new URL('../../src/magic_collector/static/js/dom-utils.js', import.meta.url));
const sandbox = {};
vm.runInNewContext(readFileSync(helperPath, 'utf8'), sandbox);

test('esc escapes every HTML-special character', () => {
    assert.equal(sandbox.esc('<b a="1">&\'</b>'), '&lt;b a=&quot;1&quot;&gt;&amp;&#39;&lt;/b&gt;');
    assert.equal(sandbox.esc(null), '');
    assert.equal(sandbox.esc(3), '3');
});

test('mana pips use Scryfall symbols and escape the alt text', () => {
    const html = sandbox.mcManaPipsHtml('{2}{W/U}');
    assert.match(html, /card-symbols\/2\.svg/);
    assert.match(html, /card-symbols\/WU\.svg/);
    assert.match(html, /alt="\{W\/U\}"/);
    assert.equal(sandbox.mcManaPipsHtml(''), '');
    assert.doesNotMatch(sandbox.mcManaPipsHtml('{"><script>}'), /<script>/);
});

test('money is formatted with its symbol, empty for zero', () => {
    assert.equal(sandbox.mcFormatMoney('€', 3.5), '€3.50');
    assert.equal(sandbox.mcFormatMoney('$', 0), '');
    assert.equal(sandbox.mcFormatMoney('$', 'x'), '');
});

test('page data is parsed from a JSON block, {} when missing or broken', () => {
    const doc = (text) => ({ getElementById: (id) => (id === 'd' && text !== null ? { textContent: text } : null) });
    assert.deepEqual({ ...sandbox.mcPageData('d', doc('{"id": 4}')) }, { id: 4 });
    assert.deepEqual({ ...sandbox.mcPageData('d', doc(null)) }, {});
    assert.deepEqual({ ...sandbox.mcPageData('d', doc('{nope')) }, {});
});
