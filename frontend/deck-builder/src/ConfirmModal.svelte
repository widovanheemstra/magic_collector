<!-- A confirmation dialog of the deck menu: Empty deck and Delete deck (checklist 6.6, 6.7).
     It opens through the menu item's data-bs-target and closes once the action worked. -->
<script lang="ts">
    import { hideModal, modalLifecycle } from './lib/modal.ts';

    let {
        id,
        title,
        text,
        confirmLabel,
        busy,
        onconfirm,
    }: {
        id: string;
        title: string;
        text: string;
        confirmLabel: string;
        busy: boolean;
        /** Resolves to null when the action worked, else the message to show. */
        onconfirm: () => Promise<string | null>;
    } = $props();

    let element: HTMLElement | undefined = $state();
    let failure: string | null = $state(null);

    $effect(() => {
        if (element) return modalLifecycle(element, () => (failure = null));
    });

    async function confirm(): Promise<void> {
        failure = await onconfirm();
        if (failure === null && element) hideModal(element);
    }
</script>

<div class="modal fade" {id} tabindex="-1" aria-labelledby={`${id}Title`} bind:this={element}>
    <div class="modal-dialog modal-dialog-centered">
        <div class="modal-content rounded-0">
            <div class="modal-body">
                <h5 class="mb-2" id={`${id}Title`}>{title}</h5>
                <p class="mc-muted mb-0">{text}</p>
                {#if failure}
                    <p class="text-danger small mt-2 mb-0" role="alert">{failure}</p>
                {/if}
            </div>
            <div class="modal-footer border-0">
                <button type="button" class="mc-btn mc-btn-secondary" data-bs-dismiss="modal">Cancel</button>
                <button type="button" class="mc-btn mc-btn-danger" disabled={busy} onclick={() => void confirm()}
                    >{confirmLabel}</button
                >
            </div>
        </div>
    </div>
</div>
