// @ts-check
/* Set cards page: filter, refresh the set from Scryfall, add the set, quick-add one copy. */
(function () {
    'use strict';
    function filterCards() {
        const q = /** @type {HTMLInputElement} */ (document.getElementById('cardSearch')).value.trim().toLowerCase();
        let shown = 0;
        /** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll('#cardsGrid [data-filter-name]')).forEach(el => {
            const match = !q || String(el.dataset.filterName).includes(q);
            el.style.display = match ? '' : 'none';
            if (match) shown++;
        });
    }

    /** @param {string | null} setCode @param {HTMLElement} btn the clicked button */
    function fetchCards(setCode, btn) {
        const button = /** @type {HTMLButtonElement} */ (btn);
        if (button) { button.disabled = true; }
        fetch('/fetch_cards/' + setCode, { method: 'POST' })
            .then(r => r.json())
            .then((/** @type {McMessageResponse} */ d) => {
                if (d.success) window.location.reload();
                else alert('Error: ' + d.message);
            })
            .catch((/** @type {Error} */ e) => alert('Error: ' + e.message));
    }

    /** @param {string | null} setCode @param {HTMLElement} btn the clicked button */
    function addSetToCollection(setCode, btn) {
        const button = /** @type {HTMLButtonElement} */ (btn);
        if (!confirm('Add 1x of every card in this set to your collection? Cards will be fetched from Scryfall if not yet loaded.')) return;
        const original = button.innerHTML;
        button.disabled = true;
        button.innerHTML = '<i data-lucide="loader"></i> Adding…';  // static markup, no data
        renderLucideIcons();
        fetch('/add_set_to_collection/' + setCode, { method: 'POST' })
            .then(r => r.json())
            .then((/** @type {McMessageResponse} */ d) => {
                if (d.success) window.location.reload();
                else alert(d.message || 'Failed');
            })
            .catch((/** @type {Error} */ e) => { alert('Error: ' + e.message); button.disabled = false; button.innerHTML = original; renderLucideIcons(); });
    }

    const actions = window.mcActions;
    actions['filter-cards'] = () => filterCards();
    actions['fetch-cards'] = el => fetchCards(el.getAttribute('data-set-code'), el);
    actions['add-set'] = el => addSetToCollection(el.getAttribute('data-set-code'), el);

    /** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll('#cardsGrid .mc-quick-add')).forEach(function(btn) {
        btn.addEventListener('click', function(e) {
            e.stopPropagation();
            e.preventDefault();
            const cardId = btn.dataset.cardId;
            fetch('/add_to_collection', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({ card_id: cardId, quantity: 1, is_foil: false })
            }).then(r => r.json()).then((/** @type {McMessageResponse} */ d) => {
                if (!d.success) { alert(d.message); return; }
                let badge = document.getElementById('badge-' + cardId + '-0');
                if (!badge) {
                    const frame = /** @type {Element} */ (btn.closest('.mc-card-frame'));  // the button sits in the tile frame
                    let wrap = frame.querySelector('.mc-qty-badges');
                    if (!wrap) { wrap = document.createElement('div'); wrap.className = 'mc-qty-badges'; frame.appendChild(wrap); }
                    badge = document.createElement('span');
                    badge.className = 'mc-qty-badge';
                    badge.id = 'badge-' + cardId + '-0';
                    wrap.prepend(badge);
                }
                const m = String(badge.textContent).match(/(\d+)/);
                badge.textContent = ((m ? parseInt(m[1]) : 0) + 1) + '×';
                badge.style.display = '';
            });
        });
    });
})();
