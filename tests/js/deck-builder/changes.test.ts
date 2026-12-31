/* What each row button of the deck builder asks the server (frontend/deck-builder/src/lib/changes.ts).
 * The server applies the rule (set, remove, move); these only build the request. */
import test from 'node:test';
import assert from 'node:assert/strict';

import { addChange, rowChange } from '../../../frontend/deck-builder/src/lib/changes.ts';

const bolt = { name: 'Ember Bolt', quantity: 4 };

test('+ asks for one copy more in the same zone', () => {
    assert.deepEqual(rowChange(bolt, false, 'plus'), {
        name: 'Ember Bolt', quantity: 5, is_sideboard: false, move: false,
    });
});

test('− asks for one copy fewer, and from one copy it removes the row', () => {
    assert.equal(rowChange(bolt, true, 'minus')?.quantity, 3);
    assert.equal(rowChange({ name: 'X', quantity: 1 }, false, 'minus')?.quantity, 0);
});

test('− never asks for fewer than zero copies', () => {
    assert.equal(rowChange({ name: 'X', quantity: 0 }, false, 'minus'), null);
});

test('× asks for zero copies, which removes the row', () => {
    assert.deepEqual(rowChange(bolt, true, 'remove'), {
        name: 'Ember Bolt', quantity: 0, is_sideboard: true, move: false,
    });
});

test('⇄ asks to move every copy to the other zone', () => {
    assert.deepEqual(rowChange(bolt, false, 'move'), {
        name: 'Ember Bolt', quantity: 4, is_sideboard: true, move: true,
    });
    assert.equal(rowChange(bolt, true, 'move')?.is_sideboard, false);
});

test('+ Main and + Side ask to add one copy (3.4, owner decision)', () => {
    assert.deepEqual(addChange('Ember Bolt', false), {
        name: 'Ember Bolt', quantity: 1, is_sideboard: false, move: false, add: true,
    });
    assert.equal(addChange('Ember Bolt', true).is_sideboard, true);
});
