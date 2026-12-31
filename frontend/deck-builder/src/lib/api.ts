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
