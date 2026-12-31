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
        onconfirm: () => Promise<boolean>;
    } = $props();

    let element: HTMLElement | undefined = $state();

    $effect(() => {
        if (element) return modalLifecycle(element);
    });

    async function confirm(): Promise<void> {
        if ((await onconfirm()) && element) hideModal(element);
    }
</script>

<div class="modal fade" {id} tabindex="-1" aria-labelledby={`${id}Title`} bind:this={element}>
    <div class="modal-dialog modal-dialog-centered">
        <div class="modal-content rounded-0">
            <div class="modal-body">
                <h5 class="mb-2" id={`${id}Title`}>{title}</h5>
                <p class="mc-muted mb-0">{text}</p>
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
