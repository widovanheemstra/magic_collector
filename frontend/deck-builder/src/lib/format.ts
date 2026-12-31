/* Pure display helpers (no DOM). Tested by tests/js/deck-builder/format.test.ts.
 *
 * Only formatting lives here: prices and values come from the server (ADR 0009).
 */
import type { OwnStatus } from './api.ts';

/** One mana symbol of a cost: its text (for alt) and the Scryfall SVG. */
export interface ManaSymbol {
    text: string;
    src: string;
}

const SYMBOL_BASE = 'https://svgs.scryfall.io/card-symbols/';

/** An amount with its currency symbol and two decimals; nothing for a missing price. */
export function formatMoney(symbol: string, amount: number | null): string {
    return amount === null ? '' : symbol + amount.toFixed(2);
}

/** The symbols of a mana cost like "{2}{W/U}", in order. */
export function manaSymbols(cost: string): ManaSymbol[] {
    return (cost.match(/\{[^{}]+\}/g) ?? []).map((text) => ({
        text,
        src: SYMBOL_BASE + text.replace(/[^0-9A-Za-z]/g, '') + '.svg',
    }));
}

/** The header's meta line, as the old builder shows it: "format · N cards · value".
 *  The format is left out when there is none, the value when it is zero. */
export function deckMetaLine(format: string, totalCards: number, symbol: string, value: number): string {
    const parts = [format, `${totalCards} cards`, value ? formatMoney(symbol, value) : ''];
    return parts.filter((part) => part !== '').join(' · ');
}

/** How a deck row's ownership reads (checklist 2.2); the status is the server's. */
export function rowOwnLabel(status: OwnStatus, own: number): string {
    switch (status) {
        case 'owned':
            return 'Owned';
        case 'partial':
            return `Have ${own}`;
        case 'missing':
            return 'Missing';
        case 'not_found':
            return 'Not found';
    }
}

/** The colour pips of the header, one Scryfall symbol per WUBRG letter. */
export function colorSymbols(letters: string[]): ManaSymbol[] {
    return letters.map((text) => ({ text, src: `${SYMBOL_BASE}${text}.svg` }));
}

/** The banner for cards a pasted list could not find (checklist 1.6); null for none. */
export function missingCardsMessage(names: string[]): string | null {
    if (names.length === 0) return null;
    const cards = names.length === 1 ? '1 card' : `${names.length} cards`;
    return `${cards} couldn't be found: ${names.join(', ')}`;
}
