<!-- The rows of one zone (main deck or sideboard): quantity, name, mana cost, the row's
     value (price x quantity, from the server) and the row buttons. -->
<script lang="ts">
    import type { DeckBuilderRow } from './lib/api.ts';
    import type { RowAction } from './lib/changes.ts';
    import { formatMoney, manaSymbols } from './lib/format.ts';

    let {
        rows,
        symbol,
        empty,
        isSideboard,
        busy,
        onaction,
    }: {
        rows: DeckBuilderRow[];
        symbol: string;
        empty: string;
        isSideboard: boolean;
        busy: boolean;
        onaction: (row: DeckBuilderRow, action: RowAction) => void;
    } = $props();

    const moveTitle = $derived(isSideboard ? 'Move to main deck' : 'Move to sideboard');
</script>

{#each rows as row (row.name)}
    <div class="mc-db-row">
        <span class="mc-db-row-qty">{row.quantity}</span>
        <span class="mc-db-row-name" title={row.name}>{row.name}</span>
        <span class="mc-db-row-cost">
            {#each manaSymbols(row.mana_cost) as pip, i (i)}
                <img class="mc-mana" src={pip.src} alt={pip.text} width="13" height="13" />
            {/each}
        </span>
        <span class="line-value" title={row.price === null ? 'No price' : undefined}>
            {row.price === null ? '—' : formatMoney(symbol, row.line_value)}
        </span>
        <span class="mc-db-row-actions">
            <button
                type="button"
                class="mc-icobtn"
                title="One fewer"
                aria-label={`One fewer ${row.name}`}
                disabled={busy}
                onclick={() => onaction(row, 'minus')}>−</button
            >
            <button
                type="button"
                class="mc-icobtn"
                title="One more"
                aria-label={`One more ${row.name}`}
                disabled={busy}
                onclick={() => onaction(row, 'plus')}>+</button
            >
            <button
                type="button"
                class="mc-icobtn"
                title={moveTitle}
                aria-label={`${moveTitle}: ${row.name}`}
                disabled={busy}
                onclick={() => onaction(row, 'move')}>⇄</button
            >
            <button
                type="button"
                class="mc-icobtn"
                title="Remove"
                aria-label={`Remove ${row.name}`}
                disabled={busy}
                onclick={() => onaction(row, 'remove')}>×</button
            >
        </span>
    </div>
{:else}
    <p class="mc-muted small">{empty}</p>
{/each}

<style>
    .line-value {
        min-width: 4.5rem;
        text-align: right;
        font-variant-numeric: tabular-nums;
    }
</style>
