/* What the advanced-search results (mounted in the modal, outside the builder's root)
 * share with the builder. One per mounted builder; main.ts creates it, DeckBuilder fills
 * it in. The fields are functions over the builder's own state, so there is one source of
 * truth and a template that calls them follows it. */

/** Add one copy of a card; resolves to null when it is in the deck, else the message. */
export type AddCard = (name: string, isSideboard: boolean) => Promise<string | null>;

export class BuilderLink {
    /** Whether the builder has a request running (its buttons are disabled meanwhile). */
    busy: () => boolean = () => false;
    add: AddCard = () => Promise.resolve(null);
}
