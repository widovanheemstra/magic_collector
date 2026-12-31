/* Pure helpers of the add-cards panel and the advanced search. Tested by
 * tests/js/deck-builder/search.test.ts. The searching itself is the server's
 * (GET /api/card_search, /api/card_names, /api/deck_advanced_search). */

/** The quick-search scopes, in the order the panel shows them (checklist 3.2). */
export const SCOPES = [
    { value: 'owned_first', label: 'Owned first' },
    { value: 'owned_only', label: 'Owned only' },
    { value: 'all', label: 'All' },
] as const;

export type Scope = (typeof SCOPES)[number]['value'];

const MIN_QUERY = 2;

/** The card search URL for a typed query, or null when it is too short to search. */
export function cardSearchUrl(query: string, scope: Scope): string | null {
    const q = query.trim();
    if (q.length < MIN_QUERY) return null;
    return '/api/card_search?' + new URLSearchParams({ q, scope }).toString();
}

/** The autocomplete URL for a typed query, or null when it is too short. */
export function cardNamesUrl(query: string): string | null {
    const q = query.trim();
    if (q.length < MIN_QUERY) return null;
    return '/api/card_names?' + new URLSearchParams({ q }).toString();
}

/** How many copies of a result you own. */
export function ownLabel(own: number): string {
    return own ? `Have ${own}` : 'Missing';
}

/** The advanced search's count line: "N results · via <engine>". */
export function resultCount(total: number, engine: string): string {
    return `${total} result${total === 1 ? '' : 's'} · via ${engine}`;
}

/** The advanced search URL for the form's fields (repeated fields, like sets, included). */
export function advancedSearchUrl(form: FormData): string {
    const params = new URLSearchParams();
    for (const [key, value] of form.entries()) {
        if (typeof value === 'string') params.append(key, value);
    }
    return '/api/deck_advanced_search?' + params.toString();
}

/** The lines of an oracle text, for rendering with line breaks. */
export function textLines(text: string): string[] {
    return text === '' ? [] : text.split('\n');
}
