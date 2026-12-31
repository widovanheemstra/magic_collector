/* What the deck builder uses from the app's shared scripts (loaded by base.html before
 * any page script). The full set is typed for static/js in typings/globals.d.ts. */
export {};

declare global {
    interface Window {
        /** The parsed JSON of a <script type="application/json"> block, or {} (dom-utils.js). */
        mcPageData(id: string, doc?: Document): unknown;
    }
}
