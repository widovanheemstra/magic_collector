<!-- The rows of one zone (main deck or sideboard), under the titles of the chosen group
     mode (checklist 2.3): quantity, name, mana cost, the row's value (price x quantity,
     from the server), whether you own it (2.2) and the row buttons. With "Show missing
     only" (4.2) the rows you own every copy of are hidden. On a saved deck, ★ makes the
     row's card the deck's cover (pressed on the current cover's row). In a commander
     format the shield marks a main-deck row as a commander (deck-builder-fixes 02). -->
<script lang="ts">
    import type { DeckBuilderGroup, DeckBuilderRow } from './lib/api.ts';
    import type { RowAction } from './lib/changes.ts';
    import { formatMoney, manaSymbols, rowOwnLabel } from './lib/format.ts';

    let {
        rows,
        groups,
        showMissing,
        symbol,
        empty,
        isSideboard,
        busy,
        onaction,
        oncover,
        coverName,
        oncommander = null,
        onhover,
    }: {
        rows: DeckBuilderRow[];
        groups: DeckBuilderGroup[];
        showMissing: boolean;
        symbol: string;
        empty: string;
        isSideboard: boolean;
        busy: boolean;
        onaction: (row: DeckBuilderRow, action: RowAction) => void;
        /** Use the row's card as the deck's cover; null hides the button (a new deck). */
        oncover: ((row: DeckBuilderRow) => void) | null;
        /** The card the current cover came from, or null. */
        coverName: string | null;
        /** Mark or unmark the row as a commander; null hides the shield (no commander format,
         *  or the sideboard). */
        oncommander?: ((row: DeckBuilderRow) => void) | null;
        /** The row under the pointer or keyboard focus, or null when it leaves. */
        onhover: (row: DeckBuilderRow | null) => void;
    } = $props();

    // lucide 0.577 "shield" (ISC, vendored in static/vendor/): the commander mark.
    const SHIELD =
        'M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 ' +
        '6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z';

    const moveTitle = $derived(isSideboard ? 'Move to main deck' : 'Move to sideboard');
    const byName = $derived(new Map(rows.map((row) => [row.name, row])));
    // The groups with their rows, leaving out the rows (and groups) the filter hides.
    const shown = $derived(
        groups
            .map((group) => ({
                title: group.title,
                rows: group.names
                    .map((name) => byName.get(name))
                    .filter((row): row is DeckBuilderRow => row !== undefined)
                    .filter((row) => !showMissing || row.status !== 'owned'),
            }))
            .filter((group) => group.rows.length > 0),
    );
</script>

{#each shown as group (group.title)}
    <div class="mc-db-group">
        <div class="mc-db-group-head"><span>{group.title}</span><span>{group.rows.length}</span></div>
        <div role="list" aria-label={group.title}>
            {#each group.rows as row (row.name)}
                <div
                    class={['mc-db-row', 'zone-row', { 'is-missing': row.status === 'not_found' }]}
                    role="listitem"
                    onmouseenter={() => onhover(row)}
                    onmouseleave={() => onhover(null)}
                >
                    <span class="mc-db-row-qty">{row.quantity}</span>
                    <span class="mc-db-row-name" title={row.name}>
                        {#if oncommander && row.is_commander}
                            <svg class="commander-mark" viewBox="0 0 24 24" width="12" height="12" role="img" aria-label="Commander">
                                <path d={SHIELD} />
                            </svg>
                        {/if}
                        {row.name}
                    </span>
                    <span class="mc-db-row-cost">
                        {#each manaSymbols(row.mana_cost) as pip, i (i)}
                            <img class="mc-mana" src={pip.src} alt={pip.text} width="13" height="13" />
                        {/each}
                    </span>
                    <span class="line-value" title={row.price === null ? 'No price' : undefined}>
                        {row.price === null ? '—' : formatMoney(symbol, row.line_value)}
                    </span>
                    <span class={['mc-db-row-own', { 'is-miss': row.status === 'not_found' }]}>
                        {rowOwnLabel(row.status, row.own)}
                    </span>
                    <span class="mc-db-row-actions">
                        {#if oncommander}
                            <button
                                type="button"
                                class={['mc-icobtn', 'commander-button', { 'is-commander': row.is_commander }]}
                                title={row.is_commander ? 'Remove as commander' : 'Make commander'}
                                aria-label={row.is_commander
                                    ? `Remove ${row.name} as commander`
                                    : `Make ${row.name} a commander`}
                                aria-pressed={row.is_commander}
                                disabled={busy}
                                onclick={() => oncommander(row)}
                            >
                                <svg viewBox="0 0 24 24" width="13" height="13" aria-hidden="true">
                                    <path d={SHIELD} />
                                </svg>
                            </button>
                        {/if}
                        {#if oncover && row.status !== 'not_found'}
                            <button
                                type="button"
                                class={['mc-icobtn', 'cover-button', { 'is-cover': row.name === coverName }]}
                                title={row.name === coverName ? 'The deck cover' : 'Use as deck cover'}
                                aria-label={`Use ${row.name} as deck cover`}
                                aria-pressed={row.name === coverName}
                                disabled={busy || row.name === coverName}
                                onclick={() => oncover(row)}>★</button
                            >
                        {/if}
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
            {/each}
        </div>
    </div>
{:else}
    <p class="mc-muted small">{rows.length > 0 ? 'You own every card here.' : empty}</p>
{/each}

<style>
    /* app.css lays out five columns; the row's value is a sixth. */
    .zone-row {
        grid-template-columns: 26px minmax(0, 1fr) auto auto auto auto;
    }

    .cover-button.is-cover,
    .commander-button.is-commander {
        color: var(--act);
        border-color: var(--act);
    }

    .commander-button svg,
    .commander-mark {
        fill: none;
        stroke: currentColor;
        stroke-width: 2;
        stroke-linecap: round;
        stroke-linejoin: round;
        vertical-align: -1px;
    }

    .commander-button.is-commander svg,
    .commander-mark {
        fill: currentColor;
    }

    .commander-mark {
        color: var(--act);
        margin-right: 3px;
    }

    .line-value {
        min-width: 4.5rem;
        text-align: right;
        font-variant-numeric: tabular-nums;
    }
</style>
