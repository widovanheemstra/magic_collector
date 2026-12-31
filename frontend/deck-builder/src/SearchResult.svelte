<!-- One quick-search result (checklist 3.3): thumbnail, name, mana symbols, how many you
     own, and "+ Main" / "+ Side". The image is the card's own Scryfall image, shown whole
     (object-fit: contain, app.css), never cropped. -->
<script lang="ts">
    import type { PickerResult } from './lib/api.ts';
    import { manaSymbols } from './lib/format.ts';
    import { ownLabel } from './lib/search.ts';

    let {
        result,
        busy,
        onadd,
    }: {
        result: PickerResult;
        busy: boolean;
        onadd: (name: string, isSideboard: boolean) => void;
    } = $props();

    const name = $derived(result.name);
</script>

<div class="mc-db-result">
    <div class="mc-db-result-main">
        {#if result.image}
            <img class="mc-db-result-img" src={result.image} alt="" loading="lazy" />
        {:else}
            <span class="mc-db-result-img"></span>
        {/if}
        <div class="mc-db-result-info">
            <span class="mc-db-result-name-cell">{result.name}</span>
            <span class="mc-db-result-cost">
                {#each manaSymbols(result.mana_cost) as pip, i (i)}
                    <img class="mc-mana" src={pip.src} alt={pip.text} width="13" height="13" />
                {/each}
            </span>
        </div>
        <span class="mc-db-result-own">{ownLabel(result.own)}</span>
    </div>
    {#if name}
        <div class="mc-db-result-acts">
            <button
                type="button"
                class="mc-tag-btn"
                aria-label={`Add ${name} to the main deck`}
                disabled={busy}
                onclick={() => onadd(name, false)}>+ Main</button
            >
            <button
                type="button"
                class="mc-tag-btn"
                aria-label={`Add ${name} to the sideboard`}
                disabled={busy}
                onclick={() => onadd(name, true)}>+ Side</button
            >
        </div>
    {/if}
</div>
