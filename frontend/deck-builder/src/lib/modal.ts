/* The builder's Bootstrap dialogs. They open through Bootstrap's data attributes
 * (data-bs-toggle="modal"); this file refills them on opening, closes them, and drops
 * their Bootstrap instance when the component goes (ADR 0009, section 5). */

/** Call `onshow` whenever the dialog opens; the cleanup disposes the Bootstrap instance. */
export function modalLifecycle(element: HTMLElement, onshow?: () => void): () => void {
    const show = () => onshow?.();
    element.addEventListener('show.bs.modal', show);
    return () => {
        element.removeEventListener('show.bs.modal', show);
        const modal = bootstrap.Modal.getInstance(element);
        if (modal === null) return;
        // spa.js hides an open dialog before it leaves the page. Bootstrap drops the `show`
        // class at the start of the hide but clears `display` only at its end, when it also
        // removes the backdrop and the page's scroll lock: dispose after that.
        if (element.style.display === 'block') {
            element.addEventListener('hidden.bs.modal', () => modal.dispose(), { once: true });
        } else {
            modal.dispose();
        }
    };
}

/** Close a dialog that is open. */
export function hideModal(element: HTMLElement): void {
    bootstrap.Modal.getInstance(element)?.hide();
}
