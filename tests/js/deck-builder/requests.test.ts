/* The message a failed request shows (frontend/deck-builder/src/lib/requests.ts). */
import test from 'node:test';
import assert from 'node:assert/strict';

import { failureMessage } from '../../../frontend/deck-builder/src/lib/requests.ts';

test("a failed answer shows the server's message", () => {
    assert.equal(failureMessage({ success: false, message: '"X" not found on Scryfall' }, 'Change failed'),
        '"X" not found on Scryfall');
});

test('an answer without a message shows the fallback', () => {
    assert.equal(failureMessage({ success: false, message: '' }, 'Change failed'), 'Change failed');
    assert.equal(failureMessage('<html>', 'Change failed'), 'Change failed');
    assert.equal(failureMessage(null, 'Change failed'), 'Change failed');
});
