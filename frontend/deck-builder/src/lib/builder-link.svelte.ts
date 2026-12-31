/* What the advanced-search results (mounted in the modal, outside the builder's root)
 * share with the builder: whether a request is running, the last message, and how to
 * add a card. One per mounted builder; main.ts creates it. */

export class BuilderLink {
    busy = $state(false);
    notice: { text: string; kind: 'error' | 'info' } | null = $state(null);
    /** Add one copy of a card; resolves to true when it is in the deck. Set by DeckBuilder. */
    add: (name: string, isSideboard: boolean) => Promise<boolean> = () => Promise.resolve(false);
}
