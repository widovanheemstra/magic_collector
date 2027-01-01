<!-- The deck builder (ADR 0009). Every number and rule comes from the server: after each
     change or deck action the component shows the view the server answers with.

     A saved deck stores every change at once, the rename too, so it is never unsaved.
     A new deck keeps its lines here until Save; the server applies each change to them
     (POST /api/deck/draft_view) and stores nothing until POST /api/deck/save_draft.
     Ticket 07: the right column, grouping, export and the deck menu (Edit, Paste, Add to
     collection, Empty, Delete), each updating the page in place (owner decision). -->
<script lang="ts">
    import { onDestroy } from 'svelte';
    import { MediaQuery } from 'svelte/reactivity';

    import AddPanel from './AddPanel.svelte';
    import ConfirmModal from './ConfirmModal.svelte';
    import DeckOverview from './DeckOverview.svelte';
    import DeckTitle from './DeckTitle.svelte';
    import EditDeckModal from './EditDeckModal.svelte';
    import PasteListModal from './PasteListModal.svelte';
    import ZoneList from './ZoneList.svelte';
    import type {
        DeckBuilderOptions,
        DeckBuilderRow,
        DeckBuilderView,
        DeckCardChange,
        DeckCardSavedResponse,
        DeckClearedResponse,
        DeckCommanderChange,
        DeckCommanderResponse,
        DeckCoverResponse,
        DeckCollectionResponse,
        DeckEdit,
        DeckRenamedResponse,
        DeckSavedResponse,
        DeckWarningsResponse,
        DraftLine,
        DraftSavedResponse,
        DraftViewResponse,
    } from './lib/api.ts';
    import type { BuilderLink } from './lib/builder-link.ts';
    import { addChange, rowChange, type RowAction } from './lib/changes.ts';
    import { exportFileName, exportText } from './lib/export.ts';
    import { colorSymbols, deckMetaLine, missingCardsMessage } from './lib/format.ts';
    import { getJson, postForm, postJson, RequestFailed } from './lib/requests.ts';

    type Notice = { text: string; kind: 'error' | 'info' };

    let {
        view: initial,
        options,
        link,
    }: { view: DeckBuilderView; options: DeckBuilderOptions; link: BuilderLink } = $props();

    // svelte-ignore state_referenced_locally (the page data is read once, at mount)
    let view: DeckBuilderView = $state(initial);
    let draft: DraftLine[] = $state([]);
    // A new deck's commanders, kept with its lines until Save (the server checks each mark).
    let draftCommanders: string[] = $state([]);
    // A new deck's cover URL, stored with it at Save (a new deck shows no cover, 1.1).
    let draftCover = $state('');
    let tab: 'main' | 'side' = $state('main');
    // svelte-ignore state_referenced_locally (the page options are read once, at mount)
    let groupMode = $state(options.group);
    let showMissing = $state(false);
    // The deck row under the pointer (or focus): the preview shows its card (owner request).
    let hovered: { name: string; isSideboard: boolean } | null = $state(null);
    let pending = $state(0);
    // Set when a new deck is dropped on purpose (Delete), so the leave guard lets go.
    let dropped = $state(false);
    const busy = $derived(pending > 0);
    // A new deck has no id until Save (the server's view also says is_new).
    const isNew = $derived(view.id === null);
    const groups = $derived(view.groups[groupMode] ?? view.groups['type']);
    const groupLabel = $derived(options.group_modes.find((m) => m.value === groupMode)?.label ?? '');
    // The filter only applies while something is missing; once nothing is, it lets go, so it
    // can never hide every row with its button gone (DeckOverview shows it only then).
    const hasMissing = $derived(view.ownership.short.length > 0 || view.ownership.not_found.length > 0);
    const filtering = $derived(showMissing && hasMissing);
    // The preview follows the hovered row only where a row can be hovered beside it: a
    // window wide enough for three columns, with a mouse. Else it shows the deck's main
    // card (owner decision, deck-builder-fixes 01). MediaQuery removes its own listener.
    const canHover = new MediaQuery('(min-width: 1024px) and (hover: hover)', true);
    const preview = $derived.by(() => {
        if (!canHover.current) return view.preview ? { src: view.preview, name: view.name } : null;
        const zone = hovered?.isSideboard ? view.sideboard : view.main;
        const row = hovered ? zone.find((r) => r.name === hovered?.name) : undefined;
        if (row?.image) return { src: row.image, name: row.name };
        return view.preview ? { src: view.preview, name: view.name } : null;
    });

    const CHANGE_FAILED = 'Change failed, try again.';
    // svelte-ignore state_referenced_locally (the page options are read once, at mount)
    let notice: Notice | null = $state(missingNotice(options.missing_cards));

    // Every request of this instance; aborted on unmount, so none finishes after leaving.
    const requests = new AbortController();
    onDestroy(() => requests.abort());

    // Requests run one after another: a Save from the leave guard (whose button
    // ignores `busy`) waits for a change still in flight and sends its result.
    let queue: Promise<unknown> = Promise.resolve();

    /** Queue one request; show its failure inline (never exception text). The notice is
     *  cleared when the request starts, so `work` may set a new one. */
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

    /** Queue a dialog's request: null when it worked, else the message to show in the dialog. */
    async function attempt(work: () => Promise<void>): Promise<string | null> {
        if (await run(work)) return null;
        return notice?.text ?? CHANGE_FAILED;
    }

    /** Show a new deck's lines and view as draft_view answered them. */
    function showDraft(answer: DraftViewResponse): void {
        draft = answer.cards;
        draftCommanders = answer.commanders;
        view = answer.view;
    }

    /** The banner for cards a pasted list could not find (checklist 1.6). */
    function missingNotice(names: string[]): Notice | null {
        const text = missingCardsMessage(names);
        return text === null ? null : { text, kind: 'error' };
    }

    /** POST /api/deck/draft_view for a new deck: its lines with one edit, and their view. */
    function draftView(edit: Record<string, unknown>): Promise<DraftViewResponse> {
        return postJson<DraftViewResponse>(
            '/api/deck/draft_view',
            {
                name: view.name,
                format: view.format,
                description: view.description,
                cards: draft,
                commanders: draftCommanders,
                ...edit,
            },
            requests.signal,
            CHANGE_FAILED,
        );
    }

    function applyChange(change: DeckCardChange): Promise<boolean> {
        return run(async () => {
            if (view.id === null) {
                showDraft(await draftView({ change }));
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

    /** ★ on a row of a saved deck: that card's art becomes the cover (stored at once). */
    function useAsCover(row: DeckBuilderRow): void {
        void run(async () => {
            const deckId = view.id;
            if (deckId === null) return;
            view = (
                await postJson<DeckCoverResponse>(
                    `/deck/${deckId}/cover`,
                    { name: row.name },
                    requests.signal,
                    CHANGE_FAILED,
                )
            ).view;
        });
    }

    /** The shield on a main-deck row: mark or unmark its card as a commander. The server
     *  refuses a third one (the notice shows why). */
    function toggleCommander(row: DeckBuilderRow): void {
        const change: DeckCommanderChange = { name: row.name, commander: !row.is_commander };
        void run(async () => {
            const deckId = view.id;
            if (deckId === null) {
                showDraft(await draftView({ commander: change }));
                return;
            }
            view = (
                await postJson<DeckCommanderResponse>(
                    `/deck/${deckId}/commander`,
                    change,
                    requests.signal,
                    CHANGE_FAILED,
                )
            ).view;
        });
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
                {
                    name: view.name,
                    description: view.description,
                    format: view.format,
                    image_url: draftCover || null,
                    cards: draft,
                    commanders: draftCommanders,
                },
                requests.signal,
                'Saving failed, try again.',
            );
            view = answer.view;
            draft = [];
            draftCommanders = [];
            draftCover = '';
            history.replaceState(history.state, '', `/deck/${answer.deck_id}${location.search}`);
            notice = missingNotice(answer.missing_cards);
        });
    }

    // --- Edit deck (checklist 6.1, 6.2) ------------------------------------------------------

    /** The fields the Edit dialog starts from. */
    function currentEdit(): Omit<DeckEdit, 'image_file'> {
        return {
            name: view.name,
            description: view.description,
            format: view.format,
            image_url: isNew ? draftCover : (view.cover?.url ?? ''),
        };
    }

    /** The header fields of POST /update_deck; it stores them all, so Paste list sends them too. */
    function headerForm(edit: Omit<DeckEdit, 'image_file'>, deckId: number): FormData {
        const form = new FormData();
        form.set('deck_id', String(deckId));
        form.set('name', edit.name);
        form.set('description', edit.description);
        form.set('format', edit.format);
        form.set('image_url', edit.image_url);
        return form;
    }

    function editDeck(edit: DeckEdit): Promise<string | null> {
        return attempt(async () => {
            // Read inside the queued work: a Save queued before it may have given the deck an id.
            const deckId = view.id;
            if (deckId === null) {
                showDraft(
                    await draftView({ name: edit.name, format: edit.format, description: edit.description }),
                );
                draftCover = edit.image_url; // only once the edit is taken
                return;
            }
            const form = headerForm(edit, deckId);
            if (edit.image_file) form.set('image_file', edit.image_file);
            await saveForm(form);
        });
    }

    /** POST /update_deck (Edit deck, Paste list) and show the saved deck; returns the answer. */
    async function saveForm(form: FormData): Promise<DeckSavedResponse> {
        const answer = await postForm<DeckSavedResponse>('/update_deck', form, requests.signal, CHANGE_FAILED);
        if (answer.view) view = answer.view;
        return answer;
    }

    /** The warnings a format would give, without saving (6.2). A read, so not queued. */
    async function previewFormat(format: string): Promise<string[]> {
        try {
            if (view.id === null) return (await draftView({ format })).view.warnings;
            const url = `/api/deck/${view.id}/warnings?format=${encodeURIComponent(format)}`;
            return (await getJson<DeckWarningsResponse>(url, requests.signal, '')).warnings;
        } catch {
            return [];
        }
    }

    // --- The deck menu: Paste list, Add to collection, Empty, Delete (6.3-6.7) --------------

    function pasteList(main: string, sideboard: string): Promise<string | null> {
        return attempt(async () => {
            const deckId = view.id;
            if (deckId === null) {
                showDraft(await draftView({ paste: { main_deck_text: main, sideboard_text: sideboard } }));
                // Not stored yet, so not looked up on Scryfall yet: Save does that and reports them.
                const unknown = view.ownership.not_found;
                if (unknown.length > 0) {
                    notice = {
                        text: `Not in the card catalog yet, looked up on Scryfall at Save: ${unknown.join(', ')}`,
                        kind: 'info',
                    };
                }
                return;
            }
            const form = headerForm(currentEdit(), deckId);
            form.set('main_deck_text', main);
            form.set('sideboard_text', sideboard);
            notice = missingNotice((await saveForm(form)).missing_cards);
        });
    }

    function navigate(url: string): void {
        if (window.spaNavigate) window.spaNavigate(url);
        else location.href = url;
    }

    function addToCollection(): void {
        if (view.id === null) {
            notice = { text: 'Save the deck first to add it to your collection.', kind: 'info' };
            return;
        }
        void run(async () => {
            const deckId = view.id;
            if (deckId === null) return;
            const answer = await postJson<DeckCollectionResponse>(
                `/deck/${deckId}/add_to_collection`,
                {},
                requests.signal,
                'Adding to your collection failed, try again.',
            );
            navigate(`/collection/${answer.group_id}`);
        });
    }

    function emptyDeck(): Promise<string | null> {
        return attempt(async () => {
            const deckId = view.id;
            if (deckId === null) {
                showDraft(await draftView({ cards: [] }));
                return;
            }
            view = (
                await postJson<DeckClearedResponse>(`/deck/${deckId}/clear`, {}, requests.signal, CHANGE_FAILED)
            ).view;
        });
    }

    function deleteDeck(): Promise<string | null> {
        return attempt(async () => {
            const deckId = view.id;
            if (deckId === null) {
                dropped = true; // nothing was stored: just leave
            } else {
                await postJson('/delete_deck', { deck_id: deckId }, requests.signal, 'Deleting failed, try again.');
            }
            navigate('/decks');
        });
    }

    // --- Export list (5.3) and grouping (2.3) ------------------------------------------------

    /** A zone's rows in the order the list shows them. */
    function shownOrder(rows: DeckBuilderRow[], zone: 'main' | 'sideboard'): DeckBuilderRow[] {
        const byName = new Map(rows.map((row) => [row.name, row]));
        return groups[zone].flatMap((group) => group.names.flatMap((name) => byName.get(name) ?? []));
    }

    function exportList(): void {
        // In a commander format the marked cards go in their own "// Commander" section.
        const main = shownOrder(view.main, 'main');
        const leads = view.has_commander ? main.filter((row) => row.is_commander) : [];
        const text = exportText(
            view.name,
            main.filter((row) => !leads.includes(row)),
            shownOrder(view.sideboard, 'sideboard'),
            leads,
        );
        if (text === null) {
            notice = { text: 'This deck has no cards to export.', kind: 'info' };
            return;
        }
        const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' }));
        const anchor = document.createElement('a');
        anchor.href = url;
        anchor.download = exportFileName(view.name);
        document.body.append(anchor);
        anchor.click();
        anchor.remove();
        setTimeout(() => URL.revokeObjectURL(url), 10_000); // some browsers read it late
    }

    /** Switch the group mode; the URL keeps it, so a reload shows the same grouping. */
    function chooseGroup(mode: string): void {
        groupMode = mode;
        const url = new URL(location.href);
        url.searchParams.set('group', mode);
        history.replaceState(history.state, '', url);
    }

    $effect(() => {
        document.title = `${view.name} - Magic Collector`;
    });

    // A new deck is unsaved until Save: spa.js offers Save / Cancel / Drop on leaving.
    $effect(() => {
        if (!isNew) return;
        const guard: McNavigationGuard = {
            isDirty: () => !dropped,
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
        {#if view.cover}
            <img
                class={['mc-head-cover', { 'mc-head-cover-card': view.cover.is_full_card }]}
                src={view.cover.url}
                alt=""
            />
        {/if}
        <div class="mc-db-head-text">
            <nav class="mc-breadcrumb">
                <a href="/decks">Decks</a>
                <span>/</span>
                <span>{view.name}</span>
            </nav>
            <div class="mc-db-title-row">
                <DeckTitle name={view.name} disabled={busy} onrename={rename} />
                {#each colorSymbols(view.colors) as pip (pip.text)}
                    <img class="mc-mana mc-mana-sm" src={pip.src} alt={pip.text} width="15" height="15" />
                {/each}
                <span class="mc-db-meta">
                    {deckMetaLine(view.format, view.total_cards, view.currency_symbol, view.value)}
                </span>
            </div>
            {#if view.cover?.credit}
                <p class="mc-credit mb-0">{view.cover.credit}</p>
            {/if}
        </div>
    </div>
    <div class="mc-db-head-actions">
        {#if isNew}
            <button class="mc-btn mc-btn-primary" type="button" disabled={busy} onclick={() => void save()}
                >Save deck</button
            >
        {/if}
        <span class="mc-db-saved" role="status">{isNew ? 'Not saved' : 'Saved'}</span>
        <button class="mc-btn mc-btn-secondary" type="button" onclick={exportList}>Export list</button>
        <div class="dropdown mc-db-menu">
            <button
                class="mc-btn mc-btn-secondary mc-btn-icon"
                type="button"
                data-bs-toggle="dropdown"
                aria-label="Deck menu"
                aria-expanded="false">⋯</button
            >
            <div class="dropdown-menu dropdown-menu-end rounded-0 border-0 shadow">
                <button class="dropdown-item" type="button" data-bs-toggle="modal" data-bs-target="#editDeckModal"
                    >Edit deck</button
                >
                <button class="dropdown-item" type="button" data-bs-toggle="modal" data-bs-target="#pasteListModal"
                    >Paste list</button
                >
                <button class="dropdown-item" type="button" disabled={busy} onclick={addToCollection}
                    >Add deck to collection</button
                >
                <div class="dropdown-divider"></div>
                <button class="dropdown-item" type="button" data-bs-toggle="modal" data-bs-target="#emptyDeckModal"
                    >Empty deck</button
                >
                <button
                    class="dropdown-item text-danger"
                    type="button"
                    data-bs-toggle="modal"
                    data-bs-target="#deleteDeckModal">Delete deck</button
                >
            </div>
        </div>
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

<div class="mc-db-body">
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
            <span class="mc-db-tab-extra">
                <span class="dropdown mc-db-groupby">
                    <button
                        type="button"
                        class="mc-db-groupby-btn"
                        data-bs-toggle="dropdown"
                        aria-label="Group cards by"
                        aria-expanded="false">Group: {groupLabel}</button
                    >
                    <div class="dropdown-menu dropdown-menu-end rounded-0 border-0 shadow">
                        {#each options.group_modes as mode (mode.value)}
                            <button
                                type="button"
                                class={['dropdown-item', { 'is-active': mode.value === groupMode }]}
                                aria-pressed={mode.value === groupMode}
                                onclick={() => chooseGroup(mode.value)}>{mode.label}</button
                            >
                        {/each}
                    </div>
                </span>
            </span>
        </div>
        <div class="mc-db-list-panel" role="tabpanel" hidden={tab !== 'main'}>
            <ZoneList
                rows={view.main}
                groups={groups.main}
                showMissing={filtering}
                symbol={view.currency_symbol}
                empty="No cards in the main deck yet. Search on the left to add one."
                isSideboard={false}
                {busy}
                onaction={(row, action) => onaction(row, false, action)}
                oncover={isNew ? null : useAsCover}
                coverName={view.cover?.card_name ?? null}
                oncommander={view.has_commander ? toggleCommander : null}
                onhover={(row) => (hovered = row && { name: row.name, isSideboard: false })}
            />
        </div>
        <div class="mc-db-list-panel" role="tabpanel" hidden={tab !== 'side'}>
            <ZoneList
                rows={view.sideboard}
                groups={groups.sideboard}
                showMissing={filtering}
                symbol={view.currency_symbol}
                empty="No cards in the sideboard yet."
                isSideboard={true}
                {busy}
                onaction={(row, action) => onaction(row, true, action)}
                oncover={isNew ? null : useAsCover}
                coverName={view.cover?.card_name ?? null}
                onhover={(row) => (hovered = row && { name: row.name, isSideboard: true })}
            />
        </div>
    </div>
    <DeckOverview {view} {preview} showMissing={filtering} ontogglemissing={() => (showMissing = !filtering)} />
</div>

<EditDeckModal
    current={currentEdit}
    formats={options.formats}
    {isNew}
    {busy}
    onsave={editDeck}
    onpreview={previewFormat}
/>
<PasteListModal {busy} onpaste={pasteList} />
<ConfirmModal
    id="emptyDeckModal"
    title={`Empty “${view.name}”?`}
    text="All cards are removed from this deck. The deck itself and your collection are not affected."
    confirmLabel="Empty deck"
    {busy}
    onconfirm={emptyDeck}
/>
<ConfirmModal
    id="deleteDeckModal"
    title={`Delete “${view.name}”?`}
    text={isNew
        ? 'This new deck is dropped. Nothing was saved yet.'
        : 'The deck and its card list are removed. Your collection is not affected.'}
    confirmLabel="Delete"
    {busy}
    onconfirm={deleteDeck}
/>
