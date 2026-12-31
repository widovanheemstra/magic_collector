<!-- The rows of one zone (main deck or sideboard): quantity, name, mana cost and the
     row's value (price x quantity, from the server). -->
<script lang="ts">
    import type { DeckBuilderRow } from './lib/api.ts';
    import { formatMoney, manaSymbols } from './lib/format.ts';

    let { rows, symbol, empty }: { rows: DeckBuilderRow[]; symbol: string; empty: string } =
        $props();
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
