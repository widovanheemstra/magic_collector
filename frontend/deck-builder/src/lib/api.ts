/* The JSON the server sends the deck builder.
 *
 * Mirrors DeckBuilderView and DeckBuilderRow in src/magic_collector/schemas/responses.py:
 * change both together.
 */

export interface DeckBuilderRow {
    name: string;
    quantity: number;
    mana_cost: string;
    type_line: string;
    price: number | null;
    line_value: number;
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
