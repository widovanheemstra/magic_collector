/* Pure display helpers of the Svelte deck builder (frontend/deck-builder/src/lib/format.ts). */
import test from 'node:test';
import assert from 'node:assert/strict';

import {
    colorSymbols,
    deckMetaLine,
    formatMoney,
    manaSymbols,
    missingCardsMessage,
    rowOwnLabel,
} from '../../../frontend/deck-builder/src/lib/format.ts';

test('money has its symbol and two decimals', () => {
    assert.equal(formatMoney('€', 3.5), '€3.50');
    assert.equal(formatMoney('$', 0), '$0.00');
});

test('a missing price is shown as nothing', () => {
    assert.equal(formatMoney('$', null), '');
});

test('mana symbols name the Scryfall SVG of each symbol', () => {
    assert.deepEqual(manaSymbols('{2}{W/U}'), [
        { text: '{2}', src: 'https://svgs.scryfall.io/card-symbols/2.svg' },
        { text: '{W/U}', src: 'https://svgs.scryfall.io/card-symbols/WU.svg' },
    ]);
});

test('an empty or symbol-free cost has no symbols', () => {
    assert.deepEqual(manaSymbols(''), []);
    assert.deepEqual(manaSymbols('no braces'), []);
});

test('characters outside letters and digits never reach the URL', () => {
    assert.deepEqual(manaSymbols('{"><x>}'), [
        { text: '{"><x>}', src: 'https://svgs.scryfall.io/card-symbols/x.svg' },
    ]);
});

test('the meta line joins format, card count and value with spaced dots', () => {
    assert.equal(deckMetaLine('standard', 8, '$', 7), 'standard · 8 cards · $7.00');
});

test('the meta line leaves out a missing format and a zero value', () => {
    assert.equal(deckMetaLine('', 0, '$', 0), '0 cards');
    assert.equal(deckMetaLine('modern', 1, '€', 0), 'modern · 1 cards');
});

test('a row says whether you own enough copies (checklist 2.2)', () => {
    assert.equal(rowOwnLabel('owned', 4), 'Owned');
    assert.equal(rowOwnLabel('partial', 2), 'Have 2');
    assert.equal(rowOwnLabel('missing', 0), 'Missing');
    assert.equal(rowOwnLabel('not_found', 0), 'Not found');
});

test('the deck colours are Scryfall symbols', () => {
    assert.deepEqual(colorSymbols(['U', 'R']), [
        { text: 'U', src: 'https://svgs.scryfall.io/card-symbols/U.svg' },
        { text: 'R', src: 'https://svgs.scryfall.io/card-symbols/R.svg' },
    ]);
});

test('cards a pasted list could not find are named (checklist 1.6)', () => {
    assert.equal(missingCardsMessage(['Foo']), "1 card couldn't be found: Foo");
    assert.equal(missingCardsMessage(['Foo', 'Bar']), "2 cards couldn't be found: Foo, Bar");
    assert.equal(missingCardsMessage([]), null);
});
