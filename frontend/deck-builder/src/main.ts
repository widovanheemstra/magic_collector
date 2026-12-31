/* Entry of the deck builder bundle (ADR 0009, section 5).
 *
 * The bundle is a classic IIFE script inside #spaContent, so it runs on every visit
 * (spa.js recreates page scripts after each swap). Each run mounts the builder and the
 * advanced-search results (in the modal, outside the builder's root), with the runtime
 * of the first run (see the end), and unmounts both when spa.js announces that the page
 * is left (`mc:page-leave`).
 */
import { mount, unmount } from 'svelte';

import AdvancedResults from './AdvancedResults.svelte';
import DeckBuilder from './DeckBuilder.svelte';
import type { DeckBuilderOptions, DeckBuilderView } from './lib/api.ts';
import { BuilderLink } from './lib/builder-link.ts';

/** Mount both components on this page and unmount them when it is left. */
function start(): void {
    const target = document.getElementById('deckBuilderRoot');
    if (target) {
        // The server always renders both blocks with the page (deck_builder.html).
        const view = window.mcPageData('deck-builder-data') as DeckBuilderView;
        const options = window.mcPageData('deck-builder-options') as DeckBuilderOptions;
        const link = new BuilderLink();
        target.replaceChildren(); // drop the <noscript> fallback
        const apps = [mount(DeckBuilder, { target, props: { view, options, link } })];
        const results = document.getElementById('deckAdvancedResults');
        const form = document.getElementById('deckAdvancedForm');
        if (results && form instanceof HTMLFormElement) {
            apps.push(mount(AdvancedResults, { target: results, props: { form, link } }));
        }
        document.addEventListener(
            'mc:page-leave',
            () => {
                for (const app of apps) void unmount(app);
            },
            { once: true },
        );
    }
}

// spa.js runs this bundle again on every visit, and each run brings its own copy of the
// Svelte runtime. Svelte never removes the `reset` listener it puts on `document` for
// form bindings, so a second runtime would add another listener per visit, holding on to
// the old runtime. The first run's runtime does every mount instead.
//
// The script's URL carries the bundle's version (`?v=<mtime>`). After a deploy, the page
// brings a new bundle with its own stylesheet and view: the first runtime must not mount
// against those, so the page loads once in full and the new bundle starts over.
const src = document.currentScript instanceof HTMLScriptElement ? document.currentScript.src : '';
window.mcDeckBuilder ??= { src, start };
if (window.mcDeckBuilder.src === src) window.mcDeckBuilder.start();
else location.reload();
