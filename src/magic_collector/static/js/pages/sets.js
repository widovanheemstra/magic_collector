// @ts-check
/* Sets page: filter by text, type and owned scope; sync the set list. */
(function () {
    'use strict';
    let SET_SCOPE = 'all';
    const actions = window.mcActions;

    /** @param {string | null} setCode */
    function viewSetCards(setCode) {
        (window.spaNavigate || (u => { window.location.href = u; }))('/cards/' + setCode);
    }

    /** @param {string | null} scope 'all' or 'owned' */
    function setSetScope(scope) {
        SET_SCOPE = String(scope);
        /** @type {HTMLElement} */ (document.getElementById('setScopeAll')).classList.toggle('is-active', scope === 'all');
        /** @type {HTMLElement} */ (document.getElementById('setScopeOwned')).classList.toggle('is-active', scope === 'owned');
        filterSets();
    }

    function filterSets() {
        const q = /** @type {HTMLInputElement} */ (document.getElementById('setSearch')).value.trim().toLowerCase();
        const type = /** @type {HTMLSelectElement} */ (document.getElementById('setTypeFilter')).value.toLowerCase();
        let shown = 0;
        /** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll('#setsGrid .set-tile')).forEach(tile => {
            const matchQ = !q || String(tile.dataset.setName).includes(q) || String(tile.dataset.setCode).includes(q);
            const matchT = !type || tile.dataset.setType === type;
            const matchS = SET_SCOPE === 'all' || tile.dataset.owned === '1';
            const show = matchQ && matchT && matchS;
            tile.style.display = show ? '' : 'none';
            if (show) shown++;
        });
    }

    async function syncSets() {
        const btn = /** @type {HTMLButtonElement} */ (document.getElementById('syncSetsBtn'));
        const original = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = '<i data-lucide="refresh-cw"></i> Syncing…';
        renderLucideIcons();
        try {
            const r = await fetch('/fetch_sets', { method: 'POST' });
            const d = /** @type {McMessageResponse} */ (await r.json());
            if (d.success) window.location.reload();
            else alert(d.message || 'Sync failed');
        } catch (e) {
            alert('Error: ' + /** @type {Error} */ (e).message);
        } finally {
            btn.disabled = false;
            btn.innerHTML = original;
            renderLucideIcons();
        }
    }

    actions['view-set'] = el => viewSetCards(el.getAttribute('data-set-code'));
    actions['set-scope'] = el => setSetScope(el.getAttribute('data-scope'));
    actions['filter-sets'] = () => filterSets();
    actions['sync-sets'] = () => syncSets();
})();
