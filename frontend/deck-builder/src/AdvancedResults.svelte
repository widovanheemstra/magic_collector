<!-- The advanced search's results (checklist 3.7), mounted in the modal under the shared,
     server-rendered form (_advanced_search_form.html). It handles the form's submit and
     its reset event; "+ Main" / "+ Side" add through the builder (BuilderLink). Card images
     are the card's own Scryfall image, shown whole, never cropped. -->
<script lang="ts">
    import type { DeckSearchResponse, DeckSearchResult } from './lib/api.ts';
    import type { BuilderLink } from './lib/builder-link.svelte.ts';
    import { manaSymbols } from './lib/format.ts';
    import { getJson } from './lib/requests.ts';
    import { advancedSearchUrl, ownLabel, resultCount, textLines } from './lib/search.ts';

    let { form, link }: { form: HTMLFormElement; link: BuilderLink } = $props();

    let results: DeckSearchResult[] | null = $state(null);
    let count = $state('');
    let failed = $state(false);
    let added = $state('');

    $effect(() => {
        window.mcAdvancedSearch?.init(form);
        let controller = new AbortController();

        async function search(event: SubmitEvent): Promise<void> {
            event.preventDefault();
            controller.abort();
            controller = new AbortController();
            const signal = controller.signal;
            added = '';
            try {
                const answer = await getJson<DeckSearchResponse>(
                    advancedSearchUrl(new FormData(form)),
                    signal,
                    'Search failed.',
                );
                results = answer.results;
                count = resultCount(answer.total_results, answer.engine);
                failed = false;
            } catch {
                if (signal.aborted) return;
                results = null;
                count = '';
                failed = true;
            }
        }

        function reset(): void {
            controller.abort();
            results = null;
            count = '';
            failed = false;
            added = '';
        }

        form.addEventListener('submit', search);
        form.addEventListener('mc-search-reset', reset);
        return () => {
            form.removeEventListener('submit', search);
            form.removeEventListener('mc-search-reset', reset);
            controller.abort();
        };
    });

    async function add(name: string, isSideboard: boolean): Promise<void> {
        added = '';
        if (await link.add(name, isSideboard)) {
            added = `Added ${name} to the ${isSideboard ? 'sideboard' : 'main deck'}.`;
        }
    }
</script>

<p class="mc-muted small mb-1" role="status">
    {#if link.notice?.kind === 'error'}
        {link.notice.text}
    {:else}
        {added || count}
    {/if}
</p>
{#if failed}
    <p class="mc-db-results-empty">Search failed.</p>
{:else if results !== null && results.length === 0}
    <p class="mc-db-results-empty">No matches.</p>
{:else if results !== null}
    <div class="mc-adv-results">
        {#each results as result (result.id)}
            <div class="mc-adv-card">
                <div class="mc-adv-card-top">
                    {#if result.image}
                        <img class="mc-adv-card-img" src={result.image} alt="" loading="lazy" />
                    {:else}
                        <span class="mc-adv-card-img"></span>
                    {/if}
                    <div class="mc-adv-card-info">
                        <span class="mc-db-result-name-cell">{result.name}</span>
                        <span class="mc-adv-card-type">{result.type_line}</span>
                        <span class="mc-db-result-cost">
                            {#each manaSymbols(result.mana_cost) as pip, i (i)}
                                <img class="mc-mana" src={pip.src} alt={pip.text} width="13" height="13" />
                            {/each}
                        </span>
                        <span class="mc-db-result-own">{ownLabel(result.own)}</span>
                    </div>
                </div>
                {#if result.oracle_text}
                    <p class="mc-adv-card-text">
                        {#each textLines(result.oracle_text) as line, i (i)}
                            {#if i > 0}<br />{/if}{line}
                        {/each}
                    </p>
                {/if}
                {#if result.abilities.length > 0}
                    <div class="mc-adv-card-abilities">{result.abilities.join(' · ')}</div>
                {/if}
                <div class="mc-db-result-acts">
                    <button
                        type="button"
                        class="mc-tag-btn"
                        aria-label={`Add ${result.name} to the main deck`}
                        disabled={link.busy}
                        onclick={() => void add(result.name, false)}>+ Main</button
                    >
                    <button
                        type="button"
                        class="mc-tag-btn"
                        aria-label={`Add ${result.name} to the sideboard`}
                        disabled={link.busy}
                        onclick={() => void add(result.name, true)}>+ Side</button
                    >
                </div>
            </div>
        {/each}
    </div>
{/if}
