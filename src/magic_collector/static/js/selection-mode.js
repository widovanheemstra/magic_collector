// @ts-check
/* Selection mode (partial _selection_mode.html): pick cards on a set, search or binder page
 * and run batch actions. Config: <script type="application/json" id="selection-config">
 * ({scope, setCode, container}). Re-run by the SPA router with each page that includes it. */
(function() {
    const CONFIG = /** @type {McSelectionConfig} */ (window.mcPageData('selection-config'));
    function boot() {
    const STORAGE_KEY = 'mc-selection:' + CONFIG.scope;
    const content = document.getElementById('spaContent') || document;
    const containerOrNull = content.querySelector(CONFIG.container);
    if (!containerOrNull) return;
    const container = containerOrNull;

    // Only outermost [data-card-id] nodes are selectable items: tiles also
    // contain a quick-add button carrying data-card-id, which must not get
    // its own check mark or count as a second selectable card.
    const items = Array.from(/** @type {NodeListOf<HTMLElement>} */ (container.querySelectorAll('[data-card-id]'))).filter(function(item) {
        const parentItem = item.parentElement && item.parentElement.closest('[data-card-id]');
        return !parentItem || !container.contains(parentItem);
    });
    /** @type {Set<string>} */
    const selected = new Set();
    let mode = false;

    // The partial always renders the toggle button next to the bar.
    const toggleBtn = /** @type {HTMLElement} */ (content.querySelector('[data-selection-toggle]'));
    const toggleLabel = content.querySelector('[data-selection-toggle-label]');
    const bar = /** @type {HTMLElement | null} */ (content.querySelector('[data-selection-bar]'));
    const selectAll = /** @type {HTMLInputElement | null} */ (content.querySelector('[data-selection-all]'));
    const countEl = content.querySelector('[data-selection-count]');

    /** @param {HTMLElement} item */
    function ensureMarker(item) {
        if (item.querySelector('.mc-select-mark')) return;
        const mark = document.createElement('span');
        mark.className = 'mc-select-mark';
        mark.setAttribute('aria-hidden', 'true');
        mark.textContent = '✓';
        (item.querySelector('.mc-card-frame') || item).appendChild(mark);
    }

    items.forEach(ensureMarker);

    /** @param {HTMLElement} item */
    function toggleItem(item) {
        const cardId = String(item.dataset.cardId);
        if (selected.has(cardId)) selected.delete(cardId);
        else selected.add(cardId);
        save();
        syncUi();
    }

    container.addEventListener('click', function(e) {
        if (!mode) return;
        const target = /** @type {Element} */ (e.target);
        const item = target.closest ? /** @type {HTMLElement | null} */ (target.closest('[data-card-id]')) : null;
        if (!item || !container.contains(item)) return;
        if (target.closest('button, input, select, textarea')) return;
        e.preventDefault();
        e.stopPropagation();
        toggleItem(item);
    }, true);

    function save() {
        if (!mode) { sessionStorage.removeItem(STORAGE_KEY); return; }
        try {
            sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ mode: true, ids: Array.from(selected) }));
        } catch (e) { /* storage unavailable */ }
    }

    function syncUi() {
        container.classList.toggle('mc-selection-on', mode);
        if (mode) {
            const pop = /** @type {HTMLElement | null} */ (document.querySelector('.mc-hover-pop'));
            if (pop) pop.style.display = 'none';
        }
        if (bar) bar.hidden = !mode;
        if (toggleLabel) toggleLabel.textContent = mode ? 'Done selecting' : 'Select cards';
        if (toggleBtn) toggleBtn.classList.toggle('mc-btn-primary', mode);
        items.forEach(function(item) {
            const picked = mode && selected.has(String(item.dataset.cardId));
            item.classList.toggle('is-selected', picked);
        });
        if (selectAll) {
            const visible = items.filter(function(item) { return item.style.display !== 'none'; });
            const ids = visible.map(function(item) { return String(item.dataset.cardId); });
            const picked = ids.filter(function(id) { return selected.has(id); }).length;
            selectAll.checked = ids.length > 0 && picked === ids.length;
            selectAll.indeterminate = picked > 0 && picked < ids.length;
        }
        if (countEl) countEl.textContent = selected.size + ' selected';
        /** @type {NodeListOf<HTMLButtonElement>} */ (content.querySelectorAll('[data-selection-action]')).forEach(function(btn) {
            btn.disabled = selected.size === 0;
        });
    }

    function restore() {
        /** @type {{mode?: boolean, ids?: string[]} | null} */
        let saved = null;
        try { saved = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || 'null'); } catch (e) { saved = null; }
        if (saved && saved.mode) {
            mode = true;
            (saved.ids || []).forEach(function(id) { selected.add(id); });
        }
    }

    function clearSelection() {
        selected.clear();
        mode = false;
        save();
        syncUi();
    }

    function selectedIds() { return Array.from(selected); }

    toggleBtn.addEventListener('click', function() {
        if (mode) {
            clearSelection();
            return;
        }
        mode = true;
        save();
        syncUi();
    });

    if (selectAll) {
        selectAll.addEventListener('change', function() {
            items.forEach(function(item) {
                if (item.style.display === 'none') return;
                if (selectAll.checked) selected.add(String(item.dataset.cardId));
                else selected.delete(String(item.dataset.cardId));
            });
            save();
            syncUi();
        });
    }

    /** @param {string} url @param {object} payload @returns {Promise<McSelectionResultResponse>} */
    function postJson(url, payload) {
        return fetch(url, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload)
        }).then(function(r) { return r.json(); });
    }

    /** @param {string} id */
    function showModal(id) {
        bootstrap.Modal.getOrCreateInstance(document.getElementById(id)).show();
    }
    /** @param {string} id */
    function hideModal(id) {
        const m = bootstrap.Modal.getInstance(document.getElementById(id));
        if (m) m.hide();
    }

    /* ── Add to collection ─────────────────────────────────────────── */
    function openCollectionConfirm() {
        postJson('/api/selection/collection/preview', { card_ids: selectedIds() }).then(function(answer) {
            const d = /** @type {McSelectionPreviewResponse} */ (answer);
            if (!d.success) { alert(d.message || 'Preview failed'); return; }
            /** @type {HTMLElement} */ (document.getElementById('selectionCollectionSummary')).textContent =
                d.count + ' card' + (d.count === 1 ? '' : 's') + ' will be added to My Collection as non-foil.';
            const tbody = /** @type {HTMLElement} */ (document.getElementById('selectionCollectionRows'));
            tbody.innerHTML = '';
            d.items.forEach(function(item) {
                const tr = document.createElement('tr');
                [item.name, String(item.before), String(item.after)].forEach(function(value, idx) {  // a null name shows as empty
                    const td = document.createElement('td');
                    if (idx) td.className = 'text-end';
                    td.textContent = value;
                    tr.appendChild(td);
                });
                tbody.appendChild(tr);
            });
            showModal('selectionCollectionModal');
        }).catch(function() { alert('Could not preview the selection'); });
    }
    /** @type {HTMLButtonElement} */ (document.getElementById('selectionCollectionConfirm')).addEventListener('click', function() {
        const btn = this;
        btn.disabled = true;
        postJson('/api/selection/collection/add', { card_ids: selectedIds() }).then(function(d) {
            btn.disabled = false;
            if (!d.success) { alert(d.message || 'Failed'); return; }
            hideModal('selectionCollectionModal');
            clearSelection();
            window.location.reload();
        }).catch(function() { btn.disabled = false; alert('Failed to add cards'); });
    });

    /* ── Remove one copy from collection ───────────────────────────── */
    /* One copy of each selected card: non-foil first, else foil. */
    function removeOneFromCollection() {
        postJson('/api/selection/collection/remove_one', { card_ids: selectedIds() }).then(function(d) {
            if (!d.success) { alert(d.message || 'Failed'); return; }
            clearSelection();
            window.location.reload();
        }).catch(function() { alert('Failed to remove cards from collection'); });
    }

    /* ── Delete from collection ────────────────────────────────────── */
    function deleteFromCollection() {
        if (!window.confirm('Delete all selected owned cards from your collection, including every copy and binder membership?')) return;
        postJson('/api/selection/collection/delete', { card_ids: selectedIds() }).then(function(d) {
            if (!d.success) { alert(d.message || 'Failed'); return; }
            clearSelection();
            window.location.reload();
        }).catch(function() { alert('Failed to delete cards from collection'); });
    }

    /* ── Picker options for binder / deck ──────────────────────────── */
    /** @param {HTMLSelectElement} select @param {McNamedId[]} options @param {string} emptyLabel */
    function fillPicker(select, options, emptyLabel) {
        select.innerHTML = '';
        const create = document.createElement('option');
        create.value = '';
        create.textContent = emptyLabel;
        select.appendChild(create);
        options.forEach(function(opt) {
            const o = document.createElement('option');
            o.value = String(opt.id);
            o.textContent = opt.name;
            select.appendChild(o);
        });
    }
    /** @type {Promise<McSelectionOptionsResponse> | null} */
    let optionsPromise = null;
    /** @returns {Promise<McSelectionOptionsResponse>} */
    function loadOptions() {
        if (!optionsPromise) {
            optionsPromise = fetch('/api/selection/options').then(function(r) { return r.json(); });
        }
        return optionsPromise;
    }

    /* ── Add to binder ─────────────────────────────────────────────── */
    function openBinderPicker() {
        loadOptions().then(function(d) {
            fillPicker(/** @type {HTMLSelectElement} */ (document.getElementById('selectionBinderSelect')), d.binders || [], 'Create new binder…');
            /** @type {HTMLInputElement} */ (document.getElementById('selectionNewBinderName')).value = '';
            showModal('selectionBinderModal');
        }).catch(function() { alert('Could not load binders'); });
    }
    /** @type {HTMLSelectElement} */ (document.getElementById('selectionBinderSelect')).addEventListener('change', function() {
        if (this.value) /** @type {HTMLInputElement} */ (document.getElementById('selectionNewBinderName')).value = '';
    });
    /** @type {HTMLButtonElement} */ (document.getElementById('selectionBinderConfirm')).addEventListener('click', function() {
        const btn = this;
        const binderId = /** @type {HTMLSelectElement} */ (document.getElementById('selectionBinderSelect')).value;
        const newName = /** @type {HTMLInputElement} */ (document.getElementById('selectionNewBinderName')).value.trim();
        /** @type {{card_ids: string[], new_name?: string, binder_id?: string}} */
        const payload = { card_ids: selectedIds() };
        if (newName) payload.new_name = newName;
        else payload.binder_id = binderId;
        btn.disabled = true;
        postJson('/api/selection/binder', payload).then(function(d) {
            btn.disabled = false;
            if (!d.success) { alert(d.message || 'Failed'); return; }
            hideModal('selectionBinderModal');
            clearSelection();
            window.location.reload();
        }).catch(function() { btn.disabled = false; alert('Failed to add to binder'); });
    });

    /* ── Add to deck ───────────────────────────────────────────────── */
    function openDeckPicker() {
        loadOptions().then(function(d) {
            fillPicker(/** @type {HTMLSelectElement} */ (document.getElementById('selectionDeckSelect')), d.decks || [], 'Create new deck…');
            /** @type {HTMLInputElement} */ (document.getElementById('selectionNewDeckName')).value = '';
            showModal('selectionDeckModal');
        }).catch(function() { alert('Could not load decks'); });
    }
    /** @type {HTMLSelectElement} */ (document.getElementById('selectionDeckSelect')).addEventListener('change', function() {
        if (this.value) /** @type {HTMLInputElement} */ (document.getElementById('selectionNewDeckName')).value = '';
    });
    /** @type {HTMLButtonElement} */ (document.getElementById('selectionDeckConfirm')).addEventListener('click', function() {
        const btn = this;
        const deckId = /** @type {HTMLSelectElement} */ (document.getElementById('selectionDeckSelect')).value;
        const newName = /** @type {HTMLInputElement} */ (document.getElementById('selectionNewDeckName')).value.trim();
        const creating = !!newName || !deckId;
        /** @type {{card_ids: string[], new_name?: string, deck_id?: string}} */
        const payload = { card_ids: selectedIds() };
        if (newName) payload.new_name = newName;
        else payload.deck_id = deckId;
        btn.disabled = true;
        postJson('/api/selection/deck', payload).then(function(d) {
            btn.disabled = false;
            if (!d.success) { alert(d.message || 'Failed'); return; }
            hideModal('selectionDeckModal');
            clearSelection();
            if (creating && d.deck_id) {
                const url = '/deck/' + d.deck_id;
                if (window.spaNavigate) window.spaNavigate(url); else window.location.href = url;
            } else {
                window.location.reload();
            }
        }).catch(function() { btn.disabled = false; alert('Failed to add to deck'); });
    });

    /* ── Export ────────────────────────────────────────────────────── */
    function exportSelection() {
        const payload = { card_ids: selectedIds(), set_code: CONFIG.setCode };
        fetch('/api/selection/export', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(payload)
        }).then(function(r) {
            if (!r.ok) throw new Error(String(r.status));
            const disposition = r.headers.get('Content-Disposition') || '';
            const match = disposition.match(/filename="?([^";]+)"?/);
            const filename = match ? match[1] : 'selection.txt';
            return r.blob().then(function(blob) { return { blob: blob, filename: filename }; });
        }).then(function(result) {
            const a = document.createElement('a');
            const url = URL.createObjectURL(result.blob);
            a.href = url;
            a.download = result.filename;
            document.body.appendChild(a);
            a.click();
            a.remove();
            setTimeout(function() { URL.revokeObjectURL(url); }, 1000);
        }).catch(function() { alert('Export failed'); });
    }

    /** @type {NodeListOf<HTMLElement>} */ (content.querySelectorAll('[data-selection-action]')).forEach(function(btn) {
        btn.addEventListener('click', function() {
            if (!selected.size) return;
            const action = btn.dataset.selectionAction;
            if (action === 'collection') openCollectionConfirm();
            else if (action === 'collection-remove') removeOneFromCollection();
            else if (action === 'collection-delete') deleteFromCollection();
            else if (action === 'binder') openBinderPicker();
            else if (action === 'deck') openDeckPicker();
            else if (action === 'export') exportSelection();
        });
    });

    restore();
    syncUi();
    }
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', boot);
    } else {
        setTimeout(boot, 0);
    }
})();
