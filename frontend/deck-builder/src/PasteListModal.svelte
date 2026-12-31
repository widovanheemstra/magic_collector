<!-- Paste list (checklist 6.3, 6.4; owner decision: the list replaces the deck's cards).
     The server parses the text, for a saved deck and a new one alike. -->
<script lang="ts">
    import { hideModal, modalLifecycle } from './lib/modal.ts';

    let {
        busy,
        onpaste,
    }: {
        busy: boolean;
        /** Resolves to null when the list is in the deck, else the message to show. */
        onpaste: (main: string, sideboard: string) => Promise<string | null>;
    } = $props();

    let element: HTMLElement | undefined = $state();
    let main = $state('');
    let sideboard = $state('');
    let failure: string | null = $state(null);
    const blank = $derived(main.trim() === '' && sideboard.trim() === '');

    $effect(() => {
        if (element) return modalLifecycle(element, () => (failure = null));
    });

    async function submit(event: SubmitEvent): Promise<void> {
        event.preventDefault();
        if (blank) return;
        failure = await onpaste(main, sideboard);
        if (failure === null) {
            main = '';
            sideboard = '';
            if (element) hideModal(element);
        }
    }
</script>

<div class="modal fade" id="pasteListModal" tabindex="-1" aria-labelledby="pasteListTitle" bind:this={element}>
    <div class="modal-dialog modal-lg">
        <div class="modal-content rounded-0">
            <form onsubmit={(event) => void submit(event)}>
                <div class="modal-header border-0 pb-0">
                    <h5 class="modal-title" id="pasteListTitle">Paste deck list</h5>
                    <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button>
                </div>
                <div class="modal-body">
                    <div class="row g-3">
                        <div class="col-md-6">
                            <label class="form-label" for="pasteMain">Main deck</label>
                            <textarea
                                id="pasteMain"
                                class="form-control"
                                rows="14"
                                placeholder={'4 Lightning Bolt\n2 Counterspell\n…'}
                                bind:value={main}
                            ></textarea>
                        </div>
                        <div class="col-md-6">
                            <label class="form-label" for="pasteSide">Sideboard</label>
                            <textarea
                                id="pasteSide"
                                class="form-control"
                                rows="14"
                                placeholder={'3 Duress\n…'}
                                bind:value={sideboard}
                            ></textarea>
                        </div>
                    </div>
                    <p class="mc-muted small mt-2 mb-0">
                        Format: <code>quantity Name</code> per line. Lines starting with <code>//</code>, a set
                        code and a collector number are ignored. The list replaces the deck's cards. Names that are
                        not in the card catalog are looked up on Scryfall when the deck is stored.
                    </p>
                    {#if failure}
                        <p class="text-danger small mt-2 mb-0" role="alert">{failure}</p>
                    {/if}
                </div>
                <div class="modal-footer border-0">
                    <button type="button" class="mc-btn mc-btn-secondary" data-bs-dismiss="modal">Cancel</button>
                    <button type="submit" class="mc-btn mc-btn-primary" disabled={busy || blank}>Save list</button>
                </div>
            </form>
        </div>
    </div>
</div>
