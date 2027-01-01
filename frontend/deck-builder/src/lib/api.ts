/* The JSON the server sends the deck builder.
 *
 * Mirrors DeckBuilderView, DeckBuilderRow and DeckBuilderOptions (and the models they use)
 * in src/magic_collector/schemas/responses.py: change both together.
 */

/** domain/deck_rules.deck_ownership: whether the collection holds every copy of a name. */
export type OwnStatus = 'owned' | 'partial' | 'missing' | 'not_found';

export interface DeckBuilderRow {
    name: string;
    quantity: number;
    mana_cost: string;
    type_line: string;
    price: number | null;
    line_value: number;
    /** Copies of this name in the collection. */
    own: number;
    status: OwnStatus;
    /** The whole card's image for the preview while the row is hovered (never an art crop). */
    image: string | null;
    /** A main-deck row the owner marked as a commander (kept in any format). */
    is_commander: boolean;
}

export interface DeckBuilderGroup {
    title: string;
    /** The names of the group's rows, in order. */
    names: string[];
}

export interface DeckBuilderZoneGroups {
    main: DeckBuilderGroup[];
    sideboard: DeckBuilderGroup[];
}

export interface DeckBuilderCurveBar {
    label: string;
    count: number;
    pct: number;
}

export interface DeckBuilderOwnership {
    owned_copies: number;
    total_copies: number;
    pct: number;
    short: string[];
    not_found: string[];
}

export interface DeckBuilderCover {
    url: string;
    is_full_card: boolean;
    /** The artist credit when the cover is a card's image (C9). */
    credit: string | null;
    /** The card the cover came from, or null (an uploaded or pasted image). */
    card_name: string | null;
}

export interface DeckBuilderView {
    id: number | null;
    is_new: boolean;
    name: string;
    format: string;
    main: DeckBuilderRow[];
    sideboard: DeckBuilderRow[];
    main_total: number;
    side_total: number;
    total_cards: number;
    value: number;
    currency_symbol: string;
    description: string;
    cover: DeckBuilderCover | null;
    colors: string[];
    /** The groups of every mode (type, color, cmc, name), so switching needs no request. */
    groups: Record<string, DeckBuilderZoneGroups>;
    curve: DeckBuilderCurveBar[];
    ownership: DeckBuilderOwnership;
    checks: string[];
    warnings: string[];
    preview: string | null;
    /** The format builds decks around a commander: the builder offers the shield button. */
    has_commander: boolean;
    /** The marked commanders in the main deck, in order. */
    commanders: string[];
}

export interface DeckBuilderOption {
    value: string;
    label: string;
}

/** The page's fixed options (deck-builder-options). */
export interface DeckBuilderOptions {
    formats: DeckBuilderOption[];
    group_modes: DeckBuilderOption[];
    group: string;
    missing_cards: string[];
}

/** A row change: POST /deck/<id>/cards, or the `change` of POST /api/deck/draft_view
 *  (DeckCardChange in schemas/requests.py). */
export interface DeckCardChange {
    name: string;
    quantity: number;
    is_sideboard: boolean;
    move: boolean;
    /** Put `quantity` copies on top of the row instead of setting it. */
    add?: boolean;
}

/** One line of an unsaved deck, as the server keeps it (DraftLine). */
export interface DraftLine {
    name: string;
    quantity: number;
    is_sideboard: boolean;
}

/** POST /deck/<id>/cards (DeckCardSavedResponse). Only `view` is read: the model's top-level
 *  totals and value are for the old builder and go at cut-over (ticket 08). */
export interface DeckCardSavedResponse {
    success: true;
    view: DeckBuilderView;
}

/** POST /api/deck/draft_view (DraftViewResponse). */
export interface DraftViewResponse {
    success: true;
    cards: DraftLine[];
    /** The draft's commanders after the edit; sent back with the next request. */
    commanders: string[];
    view: DeckBuilderView;
}

/** Mark or unmark a main-deck card as a commander: POST /deck/<id>/commander, or the
 *  `commander` edit of POST /api/deck/draft_view (DeckCommanderChange). */
export interface DeckCommanderChange {
    name: string;
    commander: boolean;
}

/** POST /deck/<id>/commander (DeckCommanderResponse). */
export interface DeckCommanderResponse {
    success: true;
    view: DeckBuilderView;
}

/** POST /api/deck/save_draft (DraftSavedResponse). */
export interface DraftSavedResponse {
    success: true;
    deck_id: number;
    missing_cards: string[];
    name: string;
    view: DeckBuilderView;
}

/** POST /update_deck (DeckSavedResponse): Edit deck and Paste list on a saved deck. */
export interface DeckSavedResponse {
    success: true;
    deck_id: number | null;
    missing_cards: string[];
    view: DeckBuilderView | null;
}

/** POST /deck/<id>/clear (DeckClearedResponse). */
export interface DeckClearedResponse {
    success: true;
    view: DeckBuilderView;
}

/** POST /deck/<id>/cover (DeckCoverResponse): a card's art is the cover. */
export interface DeckCoverResponse {
    success: true;
    view: DeckBuilderView;
}

/** POST /deck/<id>/add_to_collection (DeckCollectionResponse). */
export interface DeckCollectionResponse {
    success: true;
    group_id: number;
}

/** GET /api/deck/<id>/warnings?format= (DeckWarningsResponse). */
export interface DeckWarningsResponse {
    warnings: string[];
}

/** POST /api/deck/<id>/rename (DeckRenamedResponse). */
export interface DeckRenamedResponse {
    success: true;
    name: string;
}

/** GET /api/card_search (CardPickerResponse / PickerResult). */
export interface PickerResult {
    name: string | null;
    mana_cost: string;
    type_line: string;
    own: number;
    price: number | null;
    image: string | null;
    art_crop: string | null;
}

export interface CardPickerResponse {
    results: PickerResult[];
}

/** GET /api/card_names (NamesResponse). */
export interface NamesResponse {
    names: string[];
}

/** GET /api/deck_advanced_search (DeckSearchResponse / DeckSearchResult). */
export interface DeckSearchResult {
    id: string;
    name: string;
    mana_cost: string;
    type_line: string;
    oracle_text: string;
    abilities: string[];
    own: number;
    price: number | null;
    image: string | null;
}

export interface DeckSearchResponse {
    results: DeckSearchResult[];
    total_results: number;
    engine: string;
}

/** What the Edit deck dialog saves (POST /update_deck fields; a new deck keeps them). */
export interface DeckEdit {
    name: string;
    description: string;
    format: string;
    image_url: string;
    /** An uploaded cover; a saved deck only. */
    image_file: File | null;
}
