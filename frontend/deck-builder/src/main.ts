/* Entry of the deck builder bundle (ADR 0009, section 5).
 *
 * The bundle is a classic IIFE script inside #spaContent, so it runs on every visit
 * (spa.js recreates page scripts after each swap). Each run mounts one component and
 * unmounts it when spa.js announces that the page is left (`mc:page-leave`).
 */
import { mount, unmount } from 'svelte';

import DeckBuilder from './DeckBuilder.svelte';
import type { DeckBuilderView } from './lib/api.ts';

const target = document.getElementById('deckBuilderRoot');
if (target) {
    // The server always renders the block with the page (deck_builder.html).
    const view = window.mcPageData('deck-builder-data') as DeckBuilderView;
    target.replaceChildren(); // drop the <noscript> fallback
    const app = mount(DeckBuilder, { target, props: { view } });
    document.addEventListener(
        'mc:page-leave',
        () => {
            void unmount(app);
        },
        { once: true },
    );
}
