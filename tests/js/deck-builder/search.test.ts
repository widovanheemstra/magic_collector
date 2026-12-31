/* The deck builder's search helpers (frontend/deck-builder/src/lib/search.ts). */
import test from 'node:test';
import assert from 'node:assert/strict';

import {
    advancedSearchUrl,
    cardNamesUrl,
    cardSearchUrl,
    ownLabel,
    resultCount,
    textLines,
} from '../../../frontend/deck-builder/src/lib/search.ts';

test('the quick search needs two characters (3.1)', () => {
    assert.equal(cardSearchUrl(' b ', 'owned_first'), null);
    assert.equal(cardSearchUrl('', 'all'), null);
});

test('the quick search asks the card search with the scope (3.1, 3.2)', () => {
    assert.equal(cardSearchUrl(' Ember B ', 'owned_only'), '/api/card_search?q=Ember+B&scope=owned_only');
    assert.equal(cardSearchUrl('a&b', 'all'), '/api/card_search?q=a%26b&scope=all');
});

test('the autocomplete asks for names starting with the query, from two characters (3.6)', () => {
    assert.equal(cardNamesUrl('E'), null);
    assert.equal(cardNamesUrl(' Em '), '/api/card_names?q=Em');
});

test('a result says how many copies you have, or Missing (3.3)', () => {
    assert.equal(ownLabel(3), 'Have 3');
    assert.equal(ownLabel(0), 'Missing');
});

test('the advanced search line counts the results and names the engine (3.7)', () => {
    assert.equal(resultCount(1, 'sqlite'), '1 result · via sqlite');
    assert.equal(resultCount(12, 'sqlite'), '12 results · via sqlite');
});

test('the advanced search sends every form field, repeated ones included (3.7)', () => {
    const form = new FormData();
    form.append('card_name', 'Bolt');
    form.append('set', 'tst');
    form.append('set', 'xyz');
    assert.equal(advancedSearchUrl(form), '/api/deck_advanced_search?card_name=Bolt&set=tst&set=xyz');
});

test('oracle text keeps its line breaks', () => {
    assert.deepEqual(textLines('Flying\nVigilance'), ['Flying', 'Vigilance']);
    assert.deepEqual(textLines(''), []);
});
