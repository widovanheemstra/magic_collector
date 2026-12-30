/* Collection overview: filter binders by name, select and delete binders, the new-binder tile picker, streamed price refresh. */
(function () {
    'use strict';
    initTileImagePicker('new');

    /* Filter the binder tiles by name. While filtering, every binder counts,
       also those the overview hides (.is-filtering lifts the CSS limit); an
       empty filter restores the overview. */
    function filterBinders() {
        const q = document.getElementById('binderFilter').value.trim().toLowerCase();
        const grid = document.getElementById('bindersGrid');
        grid.classList.toggle('is-filtering', !!q);
        let shown = 0;
        grid.querySelectorAll('[data-filter-name]').forEach(function(tile) {
            const match = !q || tile.dataset.filterName.includes(q);
            tile.hidden = !match;
            if (match) shown++;
        });
        const empty = document.getElementById('binderFilterEmpty');
        if (empty) empty.hidden = shown > 0;
    }

    /* Select mode on the binder tiles, then delete the selected binders in
       one POST. A click on a tile selects it instead of opening it. */
    const binderGrid = document.getElementById('bindersGrid');
    const selectedBinders = new Set();
    let selectingBinders = false;

    function syncBinderSelect() {
        const toggle = document.getElementById('binderSelectToggle');
        const bar = document.getElementById('binderSelectBar');
        const count = selectedBinders.size;
        binderGrid.classList.toggle('is-selecting', selectingBinders);
        binderGrid.querySelectorAll('[data-binder-id]').forEach(function(tile) {
            tile.classList.toggle('is-selected', selectedBinders.has(tile.dataset.binderId));
        });
        toggle.setAttribute('aria-pressed', selectingBinders ? 'true' : 'false');
        toggle.classList.toggle('mc-btn-primary', selectingBinders);
        toggle.querySelector('[data-binder-select-label]').textContent = selectingBinders ? 'Done selecting' : 'Select';
        bar.hidden = !selectingBinders;
        document.getElementById('binderSelectCount').textContent = count + ' selected';
        const del = document.getElementById('binderDeleteButton');
        del.disabled = count === 0;
        del.textContent = 'Delete ' + count + ' binder' + (count === 1 ? '' : 's');
    }

    function toggleBinderSelect() {
        selectingBinders = !selectingBinders;
        selectedBinders.clear();
        syncBinderSelect();
    }

    if (binderGrid) {
        binderGrid.addEventListener('click', function(e) {
            if (!selectingBinders) return;
            const tile = e.target.closest('[data-binder-id]');
            if (!tile) return;
            e.preventDefault();
            e.stopPropagation();
            const id = tile.dataset.binderId;
            if (selectedBinders.has(id)) selectedBinders.delete(id);
            else selectedBinders.add(id);
            syncBinderSelect();
        }, true);
    }

    function confirmDeleteBinders() {
        const count = selectedBinders.size;
        if (!count) return;
        document.getElementById('deleteBindersSummary').textContent =
            'Delete ' + count + ' binder' + (count === 1 ? '' : 's') + '?';
        bootstrap.Modal.getOrCreateInstance(document.getElementById('deleteBindersModal')).show();
    }

    function deleteBinders() {
        const btn = document.getElementById('deleteBindersConfirm');
        btn.disabled = true;
        fetch('/collection_groups/delete', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ group_ids: Array.from(selectedBinders, Number) })
        }).then(r => r.json()).then(function(d) {
            btn.disabled = false;
            if (!d.success) { alert(d.message || 'Could not delete the binders'); return; }
            window.location.reload();
        }).catch(function() { btn.disabled = false; alert('Could not delete the binders'); });
    }

    async function updateCollectionPrices() {
        const btn = document.getElementById('updateButton');
        const status = document.getElementById('updateStatus');
        const original = btn.innerHTML;
        const errorItems = [];
        let statusText = '';
        let statusKind = '';   // '', 'is-success' or 'is-error'
        let detailsOpen = false;

        // Rebuild the status box: summary line plus, when there are errors, a
        // collapsible list of "card name: what the error means".
        function renderStatus() {
            status.className = 'mc-update-status';
            if (statusKind) status.classList.add(statusKind);
            status.hidden = false;
            status.textContent = statusText;
            if (!errorItems.length) return;

            const details = document.createElement('details');
            details.className = 'mc-error-details';
            details.open = detailsOpen;
            const summary = document.createElement('summary');
            summary.textContent = 'Show the ' + errorItems.length + ' card' +
                (errorItems.length === 1 ? '' : 's') + ' with errors';
            details.appendChild(summary);
            const list = document.createElement('ul');
            errorItems.forEach(function(item) {
                const li = document.createElement('li');
                const name = document.createElement('strong');
                name.textContent = item.card;
                li.appendChild(name);
                li.appendChild(document.createTextNode(' — ' + item.reason));
                list.appendChild(li);
            });
            details.appendChild(list);
            details.addEventListener('toggle', function() { detailsOpen = details.open; });
            status.appendChild(details);
        }

        btn.disabled = true;
        btn.innerHTML = '<i data-lucide="refresh-cw" width="15" height="15"></i> Updating…';
        renderLucideIcons();
        statusText = 'Starting price update…';
        renderStatus();

        try {
            const resp = await fetch('/update_collection_prices', {
                method: 'POST', headers: {'Content-Type': 'application/json'}
            });
            if (!resp.ok) throw new Error('HTTP ' + resp.status);

            const reader = resp.body.getReader();
            const decoder = new TextDecoder();
            let buffer = '';
            while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                buffer += decoder.decode(value, { stream: true });
                let nl;
                while ((nl = buffer.indexOf('\n')) >= 0) {
                    const line = buffer.slice(0, nl).trim();
                    buffer = buffer.slice(nl + 1);
                    if (!line) continue;
                    const msg = JSON.parse(line);
                    if (msg.type === 'progress') {
                        statusText = 'Updating prices… ' + msg.updated + ' / ' + msg.total + ' cards' +
                            (msg.errors ? ' (' + msg.errors + ' errors)' : '');
                        statusKind = '';
                        renderStatus();
                    } else if (msg.type === 'error') {
                        (msg.errors || []).forEach(function(e) { errorItems.push(e); });
                        renderStatus();
                    } else if (msg.type === 'done') {
                        // The final event carries the authoritative full error list.
                        if (Array.isArray(msg.error_details)) {
                            errorItems.length = 0;
                            msg.error_details.forEach(function(e) { errorItems.push(e); });
                        }
                        statusText = msg.message;
                        statusKind = msg.success ? 'is-success' : 'is-error';
                        renderStatus();
                    }
                }
            }
        } catch (e) {
            statusKind = 'is-error';
            statusText = 'Error: ' + e.message;
            renderStatus();
        } finally {
            btn.disabled = false;
            btn.innerHTML = original;
            renderLucideIcons();
        }
    }

    const actions = window.mcActions;
    actions['filter-binders'] = () => filterBinders();
    actions['toggle-binder-select'] = () => toggleBinderSelect();
    actions['confirm-delete-binders'] = () => confirmDeleteBinders();
    actions['delete-binders'] = () => deleteBinders();
    actions['update-prices'] = () => updateCollectionPrices();
    actions['go'] = el => (window.spaNavigate || (u => { location.href = u; }))(el.getAttribute('data-href'));
})();
