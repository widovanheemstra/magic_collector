// @ts-check
/* Settings page: currency select, data actions (sync, update prices, clear, delete decks). */
(function () {
    'use strict';
    /**
     * @param {string} url
     * @param {HTMLButtonElement} button
     * @param {string} readyText unused (kept for the call sites)
     * @param {string | null} confirmText ask first when set
     * @param {string} [redirect] navigate here on success (no caller passes it)
     */
    function handleAction(url, button, readyText, confirmText, redirect) {
        if (confirmText && !confirm(confirmText)) return;
        const original = button.innerHTML;
        button.disabled = true;
        button.textContent = 'Working…';
        fetch(url, {method: 'POST'})
            .then(r => r.text())
            .then(text => {
                const lines = text.trim().split('\n').filter(Boolean);
                const last = /** @type {McMessageResponse} */ (JSON.parse(lines[lines.length - 1] || '{}'));
                button.disabled = false;
                button.innerHTML = original;
                if (last.success) {
                    if (redirect) { /** @type {(url: string) => void} */ (window.spaNavigate)(redirect); return; }
                    alert(last.message || 'Done');
                } else {
                    alert(last.message || 'Something went wrong');
                }
            })
            .catch(() => { button.disabled = false; button.innerHTML = original; alert('Request failed'); });
    }

    /* The settings page renders every element below. */
    /** @type {HTMLSelectElement} */ (document.getElementById('currencySelect')).addEventListener('change', e => {
        const form = /** @type {HTMLFormElement} */ (document.getElementById('currencyForm'));
        form.action = String(form.dataset.actionTemplate).replace('CURRENCY', /** @type {HTMLSelectElement} */ (e.target).value);
        form.submit();
    });

    /** @type {HTMLElement} */ (document.getElementById('fetchSetsBtn')).addEventListener('click', e => {
        handleAction('/fetch_sets', /** @type {HTMLButtonElement} */ (e.target), 'Sync sets from Scryfall', null);
    });

    /** @type {HTMLElement} */ (document.getElementById('updatePricesBtn')).addEventListener('click', e => {
        handleAction('/update_collection_prices', /** @type {HTMLButtonElement} */ (e.target), 'Update collection prices', null);
    });

    /** @type {HTMLElement} */ (document.getElementById('clearCollectionBtn')).addEventListener('click', e => {
        handleAction('/clear_collection', /** @type {HTMLButtonElement} */ (e.target), 'Clear collection',
            'WARNING: this permanently removes every card from your collection. It cannot be undone. Continue?');
    });

    /** @type {HTMLElement} */ (document.getElementById('deleteAllDecksBtn')).addEventListener('click', e => {
        handleAction('/delete_all_decks', /** @type {HTMLButtonElement} */ (e.target), 'Delete all decks',
            'WARNING: this permanently deletes every deck and its card list. It cannot be undone. Continue?');
    });
})();
