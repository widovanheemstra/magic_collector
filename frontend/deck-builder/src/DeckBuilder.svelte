<!-- The deck builder (ADR 0009). Ticket 05: edit the deck list (steppers, move, remove),
     rename inline and save. Every number comes from the server: after each change the
     component shows the view the server answers with.

     A saved deck stores every change at once, the rename too, so it is never unsaved.
     A new deck keeps its lines here until Save; the server applies each change to them
     (POST /api/deck/draft_view) and stores nothing until POST /api/deck/save_draft. -->
<script lang="ts">
    import { onDestroy } from 'svelte';

    import AddPanel from './AddPanel.svelte';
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
    import type { BuilderLink } from './lib/builder-link.ts';
    import { addChange, rowChange, type RowAction } from './lib/changes.ts';
    import { deckMetaLine } from './lib/format.ts';
    import { postJson, RequestFailed } from './lib/requests.ts';

    let { view: initial, link }: { view: DeckBuilderView; link: BuilderLink } = $props();

    // svelte-ignore state_referenced_locally (the page data is read once, at mount)
    let view: DeckBuilderView = $state(initial);
    let draft: DraftLine[] = $state([]);
    let tab: 'main' | 'side' = $state('main');
    let pending = $state(0);
    const busy = $derived(pending > 0);
    // A new deck has no id until Save (the server's view also says is_new).
    const isNew = $derived(view.id === null);

    const CHANGE_FAILED = 'Change failed, try again.';
    let notice: { text: string; kind: 'error' | 'info' } | null = $state(null);

    // Every request of this instance; aborted on unmount, so none finishes after leaving.
    const requests = new AbortController();
    onDestroy(() => requests.abort());

    // Requests run one after another: a Save from the leave guard (whose button
    // ignores `busy`) waits for a change still in flight and sends its result.
    let queue: Promise<unknown> = Promise.resolve();

    /** Queue one request; show its failure inline (never exception text). */
    function run(work: () => Promise<void>): Promise<boolean> {
        pending += 1;
        const next = queue.then(async () => {
            notice = null;
            try {
                await work();
                return true;
            } catch (error) {
                if (requests.signal.aborted) return false;
                notice = {
                    text: error instanceof RequestFailed ? error.message : CHANGE_FAILED,
                    kind: 'error',
                };
                return false;
            } finally {
                pending -= 1;
            }
        });
        queue = next;
        return next;
    }

    function applyChange(change: DeckCardChange): Promise<boolean> {
        return run(async () => {
            if (view.id === null) {
                const answer = await postJson<DraftViewResponse>(
                    '/api/deck/draft_view',
                    { name: view.name, format: view.format, cards: draft, change },
                    requests.signal,
                    CHANGE_FAILED,
                );
                draft = answer.cards;
                view = answer.view;
            } else {
                const answer = await postJson<DeckCardSavedResponse>(
                    `/deck/${view.id}/cards`,
                    change,
                    requests.signal,
                    CHANGE_FAILED,
                );
                view = answer.view;
            }
        });
    }

    function onaction(row: DeckBuilderRow, isSideboard: boolean, action: RowAction): void {
        const change = rowChange(row, isSideboard, action);
        if (change !== null) void applyChange(change);
    }

    /** "+ Main" / "+ Side" from either search: one copy more (checklist 3.4 decision). */
    async function addCard(name: string, isSideboard: boolean): Promise<string | null> {
        if (await applyChange(addChange(name, isSideboard))) return null;
        return notice?.text ?? CHANGE_FAILED;
    }

    // The advanced-search results live in the modal, outside this component.
    // svelte-ignore state_referenced_locally (link is created once, in main.ts)
    Object.assign(link, { add: addCard, busy: () => busy });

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
        if (!isNew) return Promise.resolve(true);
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
        if (!isNew) return;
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
        {#if isNew}
            <button
                class="mc-btn mc-btn-primary"
                type="button"
                disabled={busy}
                onclick={() => void save()}>Save deck</button
            >
        {/if}
        <span class="mc-db-saved" role="status">{isNew ? 'Not saved' : 'Saved'}</span>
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

<div class="mc-db-body builder-body">
<AddPanel {busy} onadd={(name, isSideboard) => void addCard(name, isSideboard)} />
<div class="mc-db-list" aria-label="Deck list">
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
</div>

<style>
    /* Two columns until the right column comes back (ticket 07). */
    .builder-body {
        grid-template-columns: 260px minmax(0, 1fr);
    }

    @media (max-width: 991.98px) {
        .builder-body {
            grid-template-columns: 1fr;
        }
    }
</style>
