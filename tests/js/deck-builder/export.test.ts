/* The export list of the Svelte deck builder (frontend/deck-builder/src/lib/export.ts),
 * checklist 5.3: the same text and file name as the old builder. */
import test from 'node:test';
import assert from 'node:assert/strict';

import { exportFileName, exportText } from '../../../frontend/deck-builder/src/lib/export.ts';

const row = (name: string, quantity: number) => ({ name, quantity });

test('the list has the deck name, then each zone with "N Name" lines', () => {
    const text = exportText('Test Burn', [row('Ember Bolt', 4), row('Tide Caller', 2)], [row('Steel Guardian', 1)]);
    assert.equal(
        text,
        ['// Test Burn', '', '// Main deck', '4 Ember Bolt', '2 Tide Caller', '', '// Sideboard', '1 Steel Guardian'].join(
            '\n',
        ),
    );
});

test('a zone without cards is left out', () => {
    assert.equal(exportText('Side only', [], [row('Steel Guardian', 1)]), '// Side only\n\n\n// Sideboard\n1 Steel Guardian');
    assert.equal(exportText('Main only', [row('Ember Bolt', 4)], []), '// Main only\n\n// Main deck\n4 Ember Bolt');
});

test('a deck without cards has nothing to export', () => {
    assert.equal(exportText('Empty', [], []), null);
});

test('the file name is the deck name with dashes, or "deck"', () => {
    assert.equal(exportFileName('Test Burn: v2!'), 'Test-Burn-v2.txt');
    assert.equal(exportFileName('***'), 'deck.txt');
    assert.equal(exportFileName('Élan'), 'lan.txt');
});

test('the commanders come first, in a "// Commander" section a pasted list reads back', () => {
    // tests/domain/test_decklist.py parses this same text back to the same commander.
    assert.equal(
        exportText('Suki Deck', [row('Forest', 16)], [], [row('Suki, Kyoshi Warrior', 1)]),
        ['// Suki Deck', '', '// Commander', '1 Suki, Kyoshi Warrior', '', '// Main deck', '16 Forest'].join('\n'),
    );
    assert.equal(
        exportText('Only a commander', [], [], [row('Suki, Kyoshi Warrior', 1)]),
        '// Only a commander\n\n// Commander\n1 Suki, Kyoshi Warrior\n',
    );
});
