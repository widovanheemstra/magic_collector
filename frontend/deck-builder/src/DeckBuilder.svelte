<!-- The deck builder (ADR 0009). Read-only for now (ticket 04): the main deck and the
     sideboard with quantities, prices and totals, all computed by the server. -->
<script lang="ts">
    import type { DeckBuilderView } from './lib/api.ts';
    import { formatMoney } from './lib/format.ts';
    import ZoneList from './ZoneList.svelte';

    let { view }: { view: DeckBuilderView } = $props();
    let tab: 'main' | 'side' = $state('main');
</script>

<div class="mc-db-head">
    <div class="mc-db-head-info mc-db-head-lead">
        <div class="mc-db-head-text">
            <nav class="mc-breadcrumb">
                <a href="/decks">Decks</a>
                <span>/</span>
                <span>{view.name}</span>
            </nav>
            <div class="mc-db-title-row">
                <h1 class="mc-db-title">{view.name}</h1>
                <span class="mc-db-meta">
                    {#if view.format}{view.format} · {/if}{view.total_cards} cards{#if view.value}
                        · {formatMoney(view.currency_symbol, view.value)}{/if}
                </span>
            </div>
        </div>
    </div>
</div>

<div class="mc-db-list builder-list" aria-label="Deck list">
    <div class="mc-db-tabs" role="tablist">
        <button
            type="button"
            role="tab"
            class={['mc-db-tab', { 'is-active': tab === 'main' }]}
            aria-selected={tab === 'main'}
            onclick={() => (tab = 'main')}>Main · {view.main_total}</button
        >
        <button
            type="button"
            role="tab"
            class={['mc-db-tab', { 'is-active': tab === 'side' }]}
            aria-selected={tab === 'side'}
            onclick={() => (tab = 'side')}>Sideboard · {view.side_total}</button
        >
    </div>
    <div class="mc-db-list-panel" role="tabpanel" hidden={tab !== 'main'}>
        <ZoneList
            rows={view.main}
            symbol={view.currency_symbol}
            empty="No cards in the main deck yet."
        />
    </div>
    <div class="mc-db-list-panel" role="tabpanel" hidden={tab !== 'side'}>
        <ZoneList rows={view.sideboard} symbol={view.currency_symbol} empty="No sideboard cards." />
    </div>
</div>

<style>
    .builder-list {
        max-width: 48rem;
    }
</style>
