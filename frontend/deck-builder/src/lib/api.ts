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
