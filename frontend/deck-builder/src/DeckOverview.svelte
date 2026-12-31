<!-- The right column (checklist 4.1-4.5): the preview image, ownership, the mana curve,
     the checks and the warnings. Everything is the server's; "Show missing only" filters
     the list (decision on 4.5: the rows you do not own every copy of). -->
<script lang="ts">
    import type { DeckBuilderView } from './lib/api.ts';

    let {
        view,
        preview,
        showMissing,
        ontogglemissing,
    }: {
        view: DeckBuilderView;
        /** The image to show: the hovered row's card, else the deck's main card. */
        preview: { src: string; name: string } | null;
        showMissing: boolean;
        ontogglemissing: () => void;
    } = $props();

    const own = $derived(view.ownership);
    const complete = $derived(own.total_copies > 0 && own.owned_copies >= own.total_copies);
    const hasMissing = $derived(own.short.length > 0 || own.not_found.length > 0);
</script>

<aside class="mc-db-preview" aria-label="Deck overview">
    {#if preview}
        <!-- core.js shows the full card on hover (data-preview-src); shown whole, never cropped. -->
        <img
            class="mc-db-preview-img"
            src={preview.src}
            alt={preview.name}
            data-preview-src={preview.src}
            data-preview-name={preview.name}
        />
    {:else}
        <div class="mc-db-preview-img mc-db-preview-empty" aria-hidden="true"></div>
    {/if}

    <div class="mc-db-block">
        <div class="mc-db-block-label">Ownership</div>
        <div class="mc-db-own-num">
            {own.owned_copies} / {own.total_copies} <span class="mc-muted">owned</span>
        </div>
        <div class="mc-progress">
            <span class={{ 'is-complete': complete }} style:width={`${own.pct}%`}></span>
        </div>
        {#if hasMissing}
            <div class="mc-db-own-missing">
                {#if own.short.length > 0}
                    <span>Missing {own.short.length}:</span> {own.short.join(', ')}.
                {/if}
                {#if own.not_found.length > 0}
                    <span>Not found {own.not_found.length}:</span> {own.not_found.join(', ')}.
                {/if}
                <button type="button" class="mc-db-link" aria-pressed={showMissing} onclick={ontogglemissing}
                    >{showMissing ? 'Show all' : 'Show missing only'}</button
                >
            </div>
        {:else if own.total_copies > 0}
            <div class="mc-db-own-missing">You own every card of this deck.</div>
        {/if}
    </div>

    <div class="mc-db-block">
        <div class="mc-db-block-label">Mana curve</div>
        {#if view.curve.length > 0}
            <div class="mc-db-curve">
                {#each view.curve as bar (bar.label)}
                    <div class="mc-db-curve-col" title={`${bar.count} card${bar.count === 1 ? '' : 's'}`}>
                        <div class="mc-db-curve-bar"><span style:height={`${bar.pct}%`}></span></div>
                        <span class="mc-db-curve-label">{bar.label}</span>
                    </div>
                {/each}
            </div>
        {:else}
            <p class="mc-muted small mb-0">No cards to show.</p>
        {/if}
    </div>

    <div class="mc-db-block">
        <div class="mc-db-block-label">Checks</div>
        <ul class="mc-db-checks">
            {#each view.checks as check, i (i)}
                <li>{check}</li>
            {/each}
        </ul>
    </div>

    {#if view.warnings.length > 0}
        <div class="mc-db-block">
            <div class="mc-db-block-label">Warnings</div>
            <ul class="mc-db-warnings">
                {#each view.warnings as warning, i (i)}
                    <li>{warning}</li>
                {/each}
            </ul>
        </div>
    {/if}
</aside>
