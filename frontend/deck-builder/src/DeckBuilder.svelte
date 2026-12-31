<!-- The deck builder (ADR 0009). Ticket 05: edit the deck list (steppers, move, remove),
     rename inline and save. Every number comes from the server: after each change the
     component shows the view the server answers with.

     A saved deck stores every change at once, the rename too, so it is never unsaved.
     A new deck keeps its lines here until Save; the server applies each change to them
     (POST /api/deck/draft_view) and stores nothing until POST /api/deck/save_draft. -->
<script lang="ts">
    import { onDestroy } from 'svelte';

    import DeckTitle from './DeckTitle.svelte';
    import ZoneList from './ZoneList.svelte';
    import type {
        DeckBuilderRow,
        DeckBuilderView,
        DeckCardChange,
        DeckCardSavedResponse,
        DeckRenamedResponse,
        DraftLine,
        DraftSavedResponse,
        DraftViewResponse,
    } from './lib/api.ts';
    import { rowChange, type RowAction } from './lib/changes.ts';
    import { deckMetaLine } from './lib/format.ts';
    import { postJson, RequestFailed } from './lib/requests.ts';

    let { view: initial }: { view: DeckBuilderView } = $props();

    // svelte-ignore state_referenced_locally (the page data is read once, at mount)
    let view: DeckBuilderView = $state(initial);
    let draft: DraftLine[] = $state([]);
    let tab: 'main' | 'side' = $state('main');
    let busy = $state(false);
    let notice: { text: string; kind: 'error' | 'info' } | null = $state(null);

    // Every request of this instance; aborted on unmount, so none finishes after leaving.
    const requests = new AbortController();
    onDestroy(() => requests.abort());

    /** Run one request at a time; show its failure inline (never exception text). */
    async function run(work: () => Promise<void>): Promise<boolean> {
        busy = true;
        notice = null;
        try {
            await work();
            return true;
        } catch (error) {
            if (requests.signal.aborted) return false;
            notice = {
                text: error instanceof RequestFailed ? error.message : 'Change failed, try again.',
                kind: 'error',
            };
            return false;
        } finally {
            busy = false;
        }
    }

    function applyChange(change: DeckCardChange): Promise<boolean> {
        return run(async () => {
            if (view.id === null) {
                const answer = await postJson<DraftViewResponse>(
                    '/api/deck/draft_view',
                    { name: view.name, format: view.format, cards: draft, change },
                    requests.signal,
                    'Change failed, try again.',
                );
                draft = answer.cards;
                view = answer.view;
            } else {
                const answer = await postJson<DeckCardSavedResponse>(
                    `/deck/${view.id}/cards`,
                    change,
                    requests.signal,
                    'Change failed, try again.',
                );
                view = answer.view;
            }
        });
    }

    function onaction(row: DeckBuilderRow, isSideboard: boolean, action: RowAction): void {
        const change = rowChange(row, isSideboard, action);
        if (change !== null) void applyChange(change);
    }

    function rename(name: string): void {
        const deckId = view.id;
        if (deckId === null) {
            view = { ...view, name }; // stored with the deck at Save
            return;
        }
        void run(async () => {
            const answer = await postJson<DeckRenamedResponse>(
                `/api/deck/${deckId}/rename`,
                { name },
                requests.signal,
                'Rename failed, try again.',
            );
            view = { ...view, name: answer.name };
        });
    }

    /** Store a new deck with its lines; the page then shows the saved deck. */
    function save(): Promise<boolean> {
        if (view.id !== null) return Promise.resolve(true);
        return run(async () => {
            const answer = await postJson<DraftSavedResponse>(
                '/api/deck/save_draft',
                { name: view.name, format: view.format, cards: draft },
                requests.signal,
                'Saving failed, try again.',
            );
            view = answer.view;
            draft = [];
            history.replaceState(history.state, '', `/deck/${answer.deck_id}/builder`);
            if (answer.missing_cards.length > 0) {
                notice = {
                    text: `Not found, so left out: ${answer.missing_cards.join(', ')}`,
                    kind: 'info',
                };
            }
        });
    }

    $effect(() => {
        document.title = `${view.name} - Magic Collector`;
    });

    // A new deck is unsaved until Save: spa.js offers Save / Cancel / Drop on leaving.
    $effect(() => {
        if (view.id !== null) return;
        const guard: McNavigationGuard = {
            isDirty: () => true,
            message: () => 'This new deck has not been saved yet. Save it before leaving?',
            save,
        };
        window.mcNavigationGuard = guard;
        return () => {
            if (window.mcNavigationGuard === guard) window.mcNavigationGuard = null;
        };
    });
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
                <DeckTitle name={view.name} disabled={busy} onrename={rename} />
                <span class="mc-db-meta">
                    {deckMetaLine(view.format, view.total_cards, view.currency_symbol, view.value)}
                </span>
            </div>
        </div>
    </div>
    <div class="mc-db-head-actions">
        {#if view.id === null}
            <button
                class="mc-btn mc-btn-primary"
                type="button"
                disabled={busy}
                onclick={() => void save()}>Save deck</button
            >
        {/if}
        <span class="mc-db-saved" role="status">{view.id === null ? 'Not saved' : 'Saved'}</span>
    </div>
</div>

{#if notice}
    <div
        class={['mc-update-status', { 'is-error': notice.kind === 'error' }]}
        role={notice.kind === 'error' ? 'alert' : 'status'}
    >
        {notice.text}
    </div>
{/if}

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
            isSideboard={false}
            {busy}
            onaction={(row, action) => onaction(row, false, action)}
        />
    </div>
    <div class="mc-db-list-panel" role="tabpanel" hidden={tab !== 'side'}>
        <ZoneList
            rows={view.sideboard}
            symbol={view.currency_symbol}
            empty="No sideboard cards."
            isSideboard={true}
            {busy}
            onaction={(row, action) => onaction(row, true, action)}
        />
    </div>
</div>

<style>
    .builder-list {
        max-width: 48rem;
    }
</style>
