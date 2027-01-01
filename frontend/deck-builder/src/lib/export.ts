/* The export list (checklist 5.3): the same text and file name as the old builder.
 * Tested by tests/js/deck-builder/export.test.ts. */

export interface ExportRow {
    name: string;
    quantity: number;
}

/** "// <name>", then "// Commander", "// Main deck" and "// Sideboard" with "N Name" lines;
 *  null without cards. The commanders are main-deck cards: a pasted list with the
 *  "// Commander" section marks them again (domain/decklist.parse_decklist_text). */
export function exportText(
    name: string,
    main: ExportRow[],
    sideboard: ExportRow[],
    commanders: ExportRow[] = [],
): string | null {
    if (commanders.length === 0 && main.length === 0 && sideboard.length === 0) return null;
    const lines = [`// ${name}`, ''];
    if (commanders.length > 0) {
        lines.push('// Commander', ...commanders.map((row) => `${row.quantity} ${row.name}`), '');
    }
    if (main.length > 0) {
        lines.push('// Main deck', ...main.map((row) => `${row.quantity} ${row.name}`));
    }
    if (sideboard.length > 0) {
        lines.push('', '// Sideboard', ...sideboard.map((row) => `${row.quantity} ${row.name}`));
    }
    return lines.join('\n');
}

/** The download's name: the deck name with dashes for anything but letters and digits. */
export function exportFileName(name: string): string {
    const base = name.replace(/[^a-z0-9]+/gi, '-').replace(/^-+|-+$/g, '');
    return `${base || 'deck'}.txt`;
}
