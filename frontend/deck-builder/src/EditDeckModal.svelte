<!-- Edit deck (checklist 6.1, 6.2): name, description, format with a preview of its
     warnings, and the cover (a URL, or an upload on a saved deck). The fields are filled
     from the deck each time the dialog opens. -->
<script lang="ts">
    import type { DeckBuilderOption, DeckEdit } from './lib/api.ts';
    import { hideModal, modalLifecycle } from './lib/modal.ts';

    let {
        current,
        formats,
        isNew,
        busy,
        onsave,
        onpreview,
    }: {
        current: () => Omit<DeckEdit, 'image_file'>;
        formats: DeckBuilderOption[];
        isNew: boolean;
        busy: boolean;
        /** Resolves to null when the deck is saved, else the message to show. */
        onsave: (edit: DeckEdit) => Promise<string | null>;
        onpreview: (format: string) => Promise<string[]>;
    } = $props();

    let element: HTMLElement | undefined = $state();
    let fileInput: HTMLInputElement | undefined = $state();
    let name = $state('');
    let description = $state('');
    let format = $state('');
    let imageUrl = $state('');
    let preview: string[] = $state([]);
    let failure: string | null = $state(null);

    function fill(): void {
        const deck = current();
        name = deck.name;
        description = deck.description;
        format = formats.find((option) => option.value.toLowerCase() === deck.format.toLowerCase())?.value ?? deck.format;
        imageUrl = deck.image_url;
        preview = [];
        failure = null;
        if (fileInput) fileInput.value = '';
    }

    $effect(() => {
        if (element) return modalLifecycle(element, fill);
    });

    async function changeFormat(): Promise<void> {
        const asked = format;
        const warnings = await onpreview(asked);
        if (format === asked) preview = warnings; // a later choice wins
    }

    async function submit(event: SubmitEvent): Promise<void> {
        event.preventDefault();
        if (name.trim() === '') return;
        const edit: DeckEdit = {
            name: name.trim(),
            description,
            format,
            image_url: imageUrl.trim(),
            image_file: fileInput?.files?.[0] ?? null,
        };
        failure = await onsave(edit);
        if (failure === null && element) hideModal(element);
    }
</script>

<div class="modal fade" id="editDeckModal" tabindex="-1" aria-labelledby="editDeckTitle" bind:this={element}>
    <div class="modal-dialog">
        <form class="modal-content rounded-0" onsubmit={(event) => void submit(event)}>
            <div class="modal-header border-0 pb-0">
                <h5 class="modal-title" id="editDeckTitle">Edit deck</h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
            </div>
            <div class="modal-body">
                <div class="mb-3">
                    <label class="form-label" for="editDeckName">Name</label>
                    <input id="editDeckName" type="text" class="form-control" maxlength="200" required bind:value={name} />
                </div>
                <div class="mb-3">
                    <label class="form-label" for="editDeckDescription">Description</label>
                    <textarea id="editDeckDescription" class="form-control" rows="2" bind:value={description}></textarea>
                </div>
                <div class="mb-3">
                    <label class="form-label" for="editDeckFormat">Format</label>
                    <select
                        id="editDeckFormat"
                        class="form-control"
                        bind:value={format}
                        onchange={() => void changeFormat()}
                    >
                        <option value="">— No format —</option>
                        {#each formats as option (option.value)}
                            <option value={option.value}>{option.label}</option>
                        {/each}
                    </select>
                    {#if preview.length > 0}
                        <ul class="mc-db-warnings mt-2 mb-0" aria-label="Warnings for this format">
                            {#each preview as warning, i (i)}
                                <li>{warning}</li>
                            {/each}
                        </ul>
                    {/if}
                </div>
                <div class="mb-3">
                    <label class="form-label" for="editDeckCover">Cover image URL</label>
                    <input
                        id="editDeckCover"
                        type="text"
                        class="form-control"
                        placeholder="https://cards.scryfall.io/..."
                        bind:value={imageUrl}
                    />
                    <div class="form-text">Clear the field to remove the cover. A deck without one takes the art of the first card you add.</div>
                </div>
                {#if isNew}
                    <p class="mc-muted small mb-0">You can upload a cover image once the deck is saved.</p>
                {:else}
                    <div class="mb-3">
                        <label class="form-label" for="editDeckUpload">Or upload an image</label>
                        <input
                            id="editDeckUpload"
                            type="file"
                            class="form-control"
                            accept="image/jpeg,image/png,image/webp,image/gif"
                            bind:this={fileInput}
                        />
                    </div>
                {/if}
                {#if failure}
                    <p class="text-danger small mb-0" role="alert">{failure}</p>
                {/if}
            </div>
            <div class="modal-footer border-0">
                <button type="button" class="mc-btn mc-btn-secondary" data-bs-dismiss="modal">Cancel</button>
                <button type="submit" class="mc-btn mc-btn-primary" disabled={busy || name.trim() === ''}>Save</button>
            </div>
        </form>
    </div>
</div>
