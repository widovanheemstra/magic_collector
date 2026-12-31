/* What each row button asks the server. Pure; tested by tests/js/deck-builder/changes.test.ts.
 *
 * Only the request is built here. The rule (a quantity of 0 removes the row, a move
 * also drops the card from the other zone) is the server's: services/decks.set_card
 * for a saved deck, domain/deck_rules.apply_card_change for a new one (ADR 0009).
 */
import type { DeckCardChange } from './api.ts';

export type RowAction = 'plus' | 'minus' | 'remove' | 'move';

/** The change for a button on a row, or null when there is nothing to ask. */
export function rowChange(
    row: { name: string; quantity: number },
    isSideboard: boolean,
    action: RowAction,
): DeckCardChange | null {
    const change = (quantity: number, sideboard = isSideboard, move = false): DeckCardChange => ({
        name: row.name,
        quantity,
        is_sideboard: sideboard,
        move,
    });
    switch (action) {
        case 'plus':
            return change(row.quantity + 1);
        case 'minus':
            return row.quantity > 0 ? change(row.quantity - 1) : null;
        case 'remove':
            return change(0);
        case 'move':
            return change(row.quantity, !isSideboard, true);
    }
}

/** "+ Main" / "+ Side" on a search result: one copy more (owner decision on checklist 3.4). */
export function addChange(name: string, isSideboard: boolean): DeckCardChange {
    return { name, quantity: 1, is_sideboard: isSideboard, move: false, add: true };
}
