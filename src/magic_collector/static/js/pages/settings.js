/* Settings page: currency select, data actions (sync, update prices, clear, delete decks). */
(function () {
    'use strict';
    function handleAction(url, button, readyText, confirmText, redirect) {
        if (confirmText && !confirm(confirmText)) return;
        const original = button.innerHTML;
        button.disabled = true;
        button.textContent = 'Working…';
        fetch(url, {method: 'POST'})
            .then(r => r.text())
            .then(text => {
                const lines = text.trim().split('\n').filter(Boolean);
                const last = JSON.parse(lines[lines.length - 1] || '{}');
                button.disabled = false;
                button.innerHTML = original;
                if (last.success) {
                    if (redirect) { window.spaNavigate(redirect); return; }
                    alert(last.message || 'Done');
                } else {
                    alert(last.message || 'Something went wrong');
                }
            })
            .catch(() => { button.disabled = false; button.innerHTML = original; alert('Request failed'); });
    }

    document.getElementById('currencySelect').addEventListener('change', e => {
        const form = document.getElementById('currencyForm');
        form.action = form.dataset.actionTemplate.replace('CURRENCY', e.target.value);
        form.submit();
    });

    document.getElementById('fetchSetsBtn').addEventListener('click', e => {
        handleAction('/fetch_sets', e.target, 'Sync sets from Scryfall', null);
    });

    document.getElementById('updatePricesBtn').addEventListener('click', e => {
        handleAction('/update_collection_prices', e.target, 'Update collection prices', null);
    });

    document.getElementById('clearCollectionBtn').addEventListener('click', e => {
        handleAction('/clear_collection', e.target, 'Clear collection',
            'WARNING: this permanently removes every card from your collection. It cannot be undone. Continue?');
    });

    document.getElementById('deleteAllDecksBtn').addEventListener('click', e => {
        handleAction('/delete_all_decks', e.target, 'Delete all decks',
            'WARNING: this permanently deletes every deck and its card list. It cannot be undone. Continue?');
    });
})();
