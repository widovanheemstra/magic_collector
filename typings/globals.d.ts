/* Types for the globals the browser scripts in static/js share.
 *
 * The scripts are classic <script> files (no modules, no build step), so they
 * talk through `window`. This file only describes that contract for
 * `tsc --noEmit` (see tsconfig.json); the browser never loads it.
 * Functions that a shared script declares at top level (mcReady,
 * initTileImagePicker, openAddCardsModal, ...) are seen by tsc directly.
 */

/** A click / input / change handler registered under a data-action name. */
type McAction = (element: HTMLElement, event: Event) => void;

/** A page with unsaved work (the deck builder) registers this with the SPA router. */
interface McNavigationGuard {
    isDirty(): boolean;
    message?(): string;
    /** Resolves to true when the work is saved and navigation may go on. */
    save?(): boolean | Promise<boolean>;
    discard?(): void;
}

interface McQuantitySteppersOptions {
    /** Binder id sent with /update_collection_quantity; null or absent = the pool. */
    groupId?: number | string | null;
    /** Called after every optimistic change. */
    onChange?: () => void;
}

interface McSetTag {
    name: string;
    label: string;
}

interface McSetTagModel {
    tags: McSetTag[];
    overflow: boolean;
}

/** The parts of window.location that spaResolveHref reads. */
interface McLocationLike {
    origin: string;
    pathname: string;
}

/* Globals that a script puts on `window` (window.x = ... or root.x = ...).
 * Declared with `declare var`, as lib.dom does, so they are typed both as
 * `window.x` and as a bare `x`. Functions a shared script declares at top
 * level (mcCurrencySymbol, mcApplyInlineStyles in core.js) are not repeated. */

// dom-utils.js
declare var esc: (value: unknown) => string;
declare var mcManaPipsHtml: (cost: string | null | undefined) => string;
declare var mcFormatMoney: (symbol: string | null | undefined, amount: unknown) => string;
/** Parsed JSON of a <script type="application/json"> block; {} when it is absent or invalid. */
declare var mcPageData: (id: string, doc?: Document) => unknown;

// csrf.js
declare var csrfNeedsToken: (method: string | null | undefined, url: string, origin: string) => boolean;
declare var csrfWithToken: (init: RequestInit | null | undefined, token: string | null) => RequestInit;
declare var csrfToken: () => string | null;

// spa-href.js
declare var spaResolveHref: (href: string, location: McLocationLike) => string | null;

// search-filters.js
declare var mcSetOptionMatches: (optionText: string | null | undefined, query: string | null | undefined) => boolean;
declare var mcSetTagModel: (names: ReadonlyArray<string | null | undefined> | null | undefined) => McSetTagModel;

// advanced-search.js
declare var mcAdvancedSearch: {
    init(form: HTMLFormElement | null): void;
    initAll(scope?: ParentNode | null): void;
} | undefined;

// core.js
declare var mcActions: Record<string, McAction | undefined>;

// quantity-steppers.js
declare var mcQuantitySteppers: {
    bind(options?: McQuantitySteppersOptions): void;
};

// spa.js
declare var syncSidebar: (pathname: string) => void;
declare var spaNavigate: ((url: string, push?: boolean) => void) | undefined;
declare var mcNavigationGuard: McNavigationGuard | null | undefined;

/* The fetch wrapper in csrf.js marks itself so it is installed only once. */
interface McCsrfFetch {
    (input: RequestInfo | URL, init?: RequestInit): Promise<Response>;
    mcCsrf?: boolean;
}

/* ── Vendored libraries: only the parts the app uses ──────────────────── */

interface LucideGlobal {
    createIcons(): void;
}
declare var lucide: LucideGlobal;

interface BootstrapModal {
    show(): void;
    hide(): void;
}

declare var bootstrap: {
    Modal: {
        getInstance(element: Element | null): BootstrapModal | null;
        getOrCreateInstance(element: Element | null): BootstrapModal;
    };
};

/* ── JSON answers of the app's own endpoints ──────────────────────────────
 * Mirrors of the Pydantic response models in schemas/responses.py. Keep the
 * two in step when a response changes. */

/** One card of GET /api/card_search (PickerResult). */
interface McPickerResult {
    name: string | null;
    mana_cost: string;
    type_line: string;
    own: number;
    price: number | null;
    image: string | null;
    art_crop: string | null;
}

/** GET /api/card_search (CardPickerResponse). */
interface McCardPickerResponse {
    results?: McPickerResult[];
}

/** A write answer: MessageResponse, or ErrorsResponse (success false) on a validation error. */
interface McMessageResponse {
    success: boolean;
    message?: string;
    errors?: McFieldError[];
}

/** One entry of ErrorsResponse.errors. */
interface McFieldError {
    field: string;
    message: string;
}

/** One line of POST /api/resolve_cards (ResolvedLine). */
interface McResolvedLine {
    ok: boolean;
    line: string;
    quantity: number;
    is_foil: boolean;
    card_id?: string | null;
    name?: string | null;
    set_code?: string | null;
    note?: string | null;
    message?: string | null;
    name_part?: string | null;
}

/** POST /api/resolve_cards (ResolveCardsResponse, or ErrorsResponse). */
interface McResolveCardsResponse extends McMessageResponse {
    rows?: McResolvedLine[];
    total?: number;
}

/** The JSON block of the selection-mode partial (id "selection-config"). */
interface McSelectionConfig {
    scope: string;
    setCode?: string | null;
    /** CSS selector of the element that holds the selectable cards. */
    container: string;
}

/** POST /api/selection/collection/preview (PreviewResponse). The script reads count and items only after checking success. */
interface McSelectionPreviewResponse extends McMessageResponse {
    count: number;
    items: { card_id: string; name: string | null; before: number; after: number }[];
}

/** GET /api/selection/options (SelectionOptionsResponse). */
interface McSelectionOptionsResponse extends McMessageResponse {
    binders?: McNamedId[];
    decks?: McNamedId[];
}

interface McNamedId {
    id: number;
    name: string;
}

/** The selection write routes (SelectionResultResponse, or an error). */
interface McSelectionResultResponse extends McMessageResponse {
    added?: number | null;
    removed?: number | null;
    binder_id?: number | null;
    deck_id?: number | null;
}

/* ── Deck builder (pages/deck-view.js) ── */

/** The JSON block of deck_view.html (id "deck-data"). */
interface McDeckData {
    /** null for an unsaved new deck (/deck/new). */
    id: number | null;
    is_new: boolean;
    name: string;
    description: string;
    format: string;
    image_url: string;
}

/** One card row of an unsaved new deck, kept in the page until Save. */
interface McDraftCard {
    name: string;
    quantity: number;
    is_sideboard: boolean;
    mana_cost: string;
    own: number;
}

/** What the builder knows about a card it adds from a search result. */
interface McDraftCardMeta {
    mana_cost?: string;
    own?: number | null;
}

/** POST /deck/<id>/cards (DeckCardSavedResponse, or an error). The draft path answers the same shape. */
interface McDeckCardSavedResponse extends McMessageResponse {
    main_total?: number;
    side_total?: number;
    value?: number;
}

/** GET /api/deck/<id>/warnings (DeckWarningsResponse). */
interface McDeckWarningsResponse {
    warnings?: unknown[];
    format?: string | null;
    error?: string | null;
}

/** One card of GET /api/deck_advanced_search (DeckSearchResult). */
interface McDeckSearchResult {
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

/** GET /api/deck_advanced_search (DeckSearchResponse, or an error). */
interface McDeckSearchResponse extends Partial<McMessageResponse> {
    results?: McDeckSearchResult[];
    total_results?: number;
    engine?: string;
}

/** POST /update_deck (DeckSavedResponse, or an error). */
interface McDeckSavedResponse extends McMessageResponse {
    deck_id?: number | null;
    missing_cards?: string[];
}

/** POST /deck/<id>/add_to_collection (DeckCollectionResponse, or an error). */
interface McDeckCollectionResponse extends McMessageResponse {
    group_id?: number;
    group_name?: string;
    added?: number;
    missing_cards?: string[];
}

/** POST /api/deck/save_draft (DraftSavedResponse, or an error). */
interface McDraftSavedResponse extends McMessageResponse {
    deck_id?: number;
    missing_cards?: string[];
    name?: string;
}

/** POST /api/deck/<id>/rename (DeckRenamedResponse, or an error). */
interface McDeckRenamedResponse extends McMessageResponse {
    name?: string;
}

/** GET /api/card_names (NamesResponse). */
interface McNamesResponse {
    names?: string[];
}

/* ── Streamed price refresh (POST /update_collection_prices, NDJSON) ── */

interface McPriceRefreshError {
    card: string;
    reason: string;
}

/** One NDJSON line: PriceProgressEvent, PriceErrorEvent or PriceDoneEvent. */
type McPriceEvent =
    | { type: 'progress'; updated: number; errors: number; total: number }
    | { type: 'error'; errors: McPriceRefreshError[] }
    | {
          type: 'done';
          success: boolean;
          total: number;
          updated: number;
          errors: number;
          skipped: number;
          error_details: McPriceRefreshError[];
          message: string;
      };

/** POST /update_collection_quantity (QuantityResponse, or an error). */
interface McQuantityResponse extends McMessageResponse {
    non_foil_qty?: number;
    foil_qty?: number;
    new_quantity?: number | null;
}
