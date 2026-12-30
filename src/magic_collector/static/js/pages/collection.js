/* Collection overview: filter binders by name, the new-binder tile picker, streamed price refresh. */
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
    actions['update-prices'] = () => updateCollectionPrices();
    actions['go'] = el => (window.spaNavigate || (u => { location.href = u; }))(el.getAttribute('data-href'));
})();
