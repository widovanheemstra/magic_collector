<!-- The left column: quick search with its scope, the name autocomplete and the button
     that opens the advanced search (checklist 3.1-3.3, 3.5, 3.6). Typing 2+ characters
     searches after 180 ms; each new search cancels the one before. -->
<script lang="ts">
    import SearchResult from './SearchResult.svelte';
    import type { CardPickerResponse, NamesResponse, PickerResult } from './lib/api.ts';
    import { getJson } from './lib/requests.ts';
    import { cardNamesUrl, cardSearchUrl, SCOPES, type Scope } from './lib/search.ts';

    let {
        busy,
        onadd,
    }: { busy: boolean; onadd: (name: string, isSideboard: boolean) => void } = $props();

    const DEBOUNCE_MS = 180;

    let query = $state('');
    let scope: Scope = $state('owned_first');
    let results: PickerResult[] | null = $state(null);
    let failed = $state(false);
    let names: string[] = $state([]);

    /** Run `work` 180 ms after the last change; the cleanup cancels the timer and the request. */
    function debounced(url: string | null, work: (url: string, signal: AbortSignal) => Promise<void>) {
        if (url === null) return undefined;
        const controller = new AbortController();
        const timer = setTimeout(() => void work(url, controller.signal), DEBOUNCE_MS);
        return () => {
            clearTimeout(timer);
            controller.abort();
        };
    }

    $effect(() => {
        const url = cardSearchUrl(query, scope);
        if (url === null) {
            results = null;
            failed = false;
        }
        return debounced(url, async (searchUrl, signal) => {
            try {
                const answer = await getJson<CardPickerResponse>(searchUrl, signal, 'Search failed.');
                results = answer.results;
                failed = false;
            } catch {
                if (signal.aborted) return;
                results = null;
                failed = true;
            }
        });
    });

    $effect(() => {
        const url = cardNamesUrl(query);
        if (url === null) names = [];
        return debounced(url, async (namesUrl, signal) => {
            try {
                names = (await getJson<NamesResponse>(namesUrl, signal, '')).names;
            } catch {
                if (!signal.aborted) names = [];
            }
        });
    });
</script>

<aside class="mc-db-add" aria-label="Add cards">
    <div class="mc-search">
        <input
            type="search"
            placeholder="Add card by name or type…"
            autocomplete="off"
            spellcheck="false"
            list="deckBuilderCardNames"
            aria-label="Search cards to add"
            bind:value={query}
        />
        <datalist id="deckBuilderCardNames">
            {#each names as name (name)}
                <option value={name}></option>
            {/each}
        </datalist>
    </div>
    <div class="mc-seg" role="group" aria-label="Search scope">
        {#each SCOPES as option (option.value)}
            <button
                type="button"
                class={['mc-seg-opt', { 'is-active': scope === option.value }]}
                aria-pressed={scope === option.value}
                onclick={() => (scope = option.value)}>{option.label}</button
            >
        {/each}
    </div>
    <button
        type="button"
        class="mc-btn mc-btn-secondary"
        data-bs-toggle="modal"
        data-bs-target="#deckAdvancedSearchModal">Advanced search</button
    >
    <div class="mc-db-results" aria-live="polite">
        {#if failed}
            <p class="mc-db-results-empty">Search failed.</p>
        {:else if results !== null && results.length === 0}
            <p class="mc-db-results-empty">No matches.</p>
        {:else if results !== null}
            {#each results as result, i (`${result.name}-${i}`)}
                <SearchResult {result} {busy} {onadd} />
            {/each}
        {/if}
    </div>
</aside>
