/* What the deck builder uses from the app's shared scripts (loaded by base.html before
 * any page script). The full set is typed for static/js in typings/globals.d.ts. */
export {};

declare global {
    /** spa.js asks this before it leaves a page with unsaved work. */
    interface McNavigationGuard {
        isDirty(): boolean;
        message?(): string;
        /** Resolves to true when the work is saved and navigation may go on. */
        save?(): boolean | Promise<boolean>;
        discard?(): void;
    }

    /** The part of Bootstrap's Modal (static/vendor) the builder's dialogs use. */
    interface BootstrapModal {
        hide(): void;
        dispose(): void;
    }

    // Bootstrap's bundle, loaded by base.html.
    var bootstrap: {
        Modal: { getInstance(element: Element): BootstrapModal | null };
    };

    interface Window {
        /** spa.js: go to a page of the app (after the leave-page guard). */
        spaNavigate?(url: string, push?: boolean): void;
        /** The parsed JSON of a <script type="application/json"> block, or {} (dom-utils.js). */
        mcPageData(id: string, doc?: Document): unknown;
        mcNavigationGuard?: McNavigationGuard | null;
        /** advanced-search.js: binds the shared advanced-search form (idempotent). */
        mcAdvancedSearch?: { init(form: HTMLFormElement | null): void };
        /** main.ts: the first run's bundle URL and its start(), which mounts with its runtime. */
        mcDeckBuilder?: { src: string; start: () => void };
    }
}
