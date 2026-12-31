// @ts-check
/* The "Add cards" modal (in base.html): paste or type lines, preview, add to a binder.
 * Server-side parse and resolve: /api/resolve_cards and /bulk_add.
 * Opened by data-action="open-add-cards" (optional data-group-id). Loaded once. */
/* Server-side parse + resolve; see /api/resolve_cards and /bulk_add. */
/** @type {McResolvedLine[]} */
let bulkRows = [];
/** @type {ReturnType<typeof setTimeout> | undefined} */
let bulkTimer;

/** @param {string | null} groupId preselect this binder (null = keep the current choice) */
function openAddCardsModal(groupId) {
    if (groupId) {
        const sel = /** @type {HTMLSelectElement} */ (document.getElementById('addCardsGroup'));
        const opt = sel.querySelector('option[value="' + groupId + '"]');
        if (opt) sel.value = groupId;
        else {
            const o = document.createElement('option');
            o.value = groupId;
            o.textContent = 'Current binder';
            sel.appendChild(o);
            sel.value = groupId;
        }
    }
    const modal = bootstrap.Modal.getOrCreateInstance(document.getElementById('addCardsModal'));
    modal.show();
    const input = /** @type {HTMLTextAreaElement} */ (document.getElementById('addCardsText'));
    if (input.value.trim()) scheduleParse();
}

function scheduleParse() {
    clearTimeout(bulkTimer);
    bulkTimer = setTimeout(parseBulkText, 500);
}

function parseBulkText() {
    const text = /** @type {HTMLTextAreaElement} */ (document.getElementById('addCardsText')).value;
    const forceFoil = /** @type {HTMLInputElement} */ (document.getElementById('addCardsFoil')).checked;
    const lines = text.split('\n').map(l => l.trim()).filter(Boolean);
    if (!lines.length) {
        bulkRows = [];
        renderBulkPreview();
        return;
    }
    fetch('/api/resolve_cards', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({lines: lines, force_foil: forceFoil})
    }).then(r => r.json()).then((/** @type {McResolveCardsResponse} */ d) => {
        if (!d.success) { return; }
        bulkRows = /** @type {McResolvedLine[]} */ (d.rows);  // a success answer always has rows
        renderBulkPreview();
    }).catch(() => {});
}

function renderBulkPreview() {
    const box = /** @type {HTMLElement} */ (document.getElementById('addCardsPreview'));
    const list = /** @type {HTMLElement} */ (document.getElementById('addCardsRows'));
    const okRows = bulkRows.filter(r => r.ok);
    list.innerHTML = '';
    bulkRows.forEach((row, i) => {
        const li = document.createElement('li');
        li.className = 'mc-bulk-row' + (row.ok ? '' : ' is-bad');
        const label = document.createElement('span');
        label.className = 'mc-bulk-label';
        label.textContent = row.ok
            ? row.name + ' (' + row.set_code + ')'
            : (row.name_part || row.line);
        const meta = document.createElement('span');
        meta.className = 'mc-bulk-meta';
        meta.textContent = String(row.quantity) + '×' + (row.is_foil ? ' ★F' : '') +
            (row.ok ? '' : ' · ' + row.message);
        li.appendChild(label);
        li.appendChild(meta);
        const del = document.createElement('button');
        del.type = 'button';
        del.className = 'mc-icobtn';
        del.innerHTML = '<i data-lucide="x" width="13" height="13"></i>';
        del.addEventListener('click', () => {
            bulkRows.splice(i, 1);
            renderBulkPreview();
        });
        li.appendChild(del);
        list.appendChild(li);
    });
    if (bulkRows.length) renderLucideIcons();
    box.hidden = !bulkRows.length;
    const submit = /** @type {HTMLButtonElement} */ (document.getElementById('addCardsSubmit'));
    submit.disabled = !okRows.length;
    submit.textContent = okRows.length ? 'Add ' + okRows.reduce((s, r) => s + r.quantity, 0) + ' cards' : 'Add cards';
    const title = document.getElementById('addCardsPreviewTitle');
    if (title) title.textContent = okRows.length + ' of ' + bulkRows.length + ' lines found';
}

function submitBulkAdd() {
    const okRows = bulkRows.filter(r => r.ok);
    if (!okRows.length) return;
    const submit = /** @type {HTMLButtonElement} */ (document.getElementById('addCardsSubmit'));
    submit.disabled = true;
    fetch('/bulk_add', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({
            group_id: /** @type {HTMLSelectElement} */ (document.getElementById('addCardsGroup')).value,
            cards: okRows.map(r => ({card_id: r.card_id, quantity: r.quantity, is_foil: r.is_foil}))
        })
    }).then(r => r.json()).then((/** @type {McMessageResponse} */ d) => {
        if (d.success) {
            const modal = bootstrap.Modal.getInstance(document.getElementById('addCardsModal'));
            if (modal) modal.hide();
            window.location.reload();
        } else {
            alert(d.message);
            submit.disabled = false;
        }
    }).catch(() => { submit.disabled = false; alert('Add failed'); });
}

/* base.html renders the modal on every page, so its elements are always there. */
const addCardsText = /** @type {HTMLTextAreaElement} */ (document.getElementById('addCardsText'));
addCardsText.addEventListener('input', scheduleParse);
/** @type {HTMLElement} */ (document.getElementById('addCardsFoil')).addEventListener('change', () => {
    if (addCardsText.value.trim()) parseBulkText();
});
/** @type {HTMLElement} */ (document.getElementById('addCardsSubmit')).addEventListener('click', submitBulkAdd);
/** @type {HTMLElement} */ (document.getElementById('addCardsClear')).addEventListener('click', () => {
    bulkRows = [];
    addCardsText.value = '';
    renderBulkPreview();
});

/* Quick add: resolve one line and stash it in the parsed list. */
/** @type {HTMLElement} */ (document.getElementById('addCardsQuickBtn')).addEventListener('click', quickAddCard);
/** @type {HTMLElement} */ (document.getElementById('addCardsQuick')).addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); quickAddCard(); }
});

function quickAddCard() {
    const quick = /** @type {HTMLInputElement} */ (document.getElementById('addCardsQuick'));
    const name = quick.value.trim();
    if (!name) return;
    const btn = /** @type {HTMLButtonElement} */ (document.getElementById('addCardsQuickBtn'));
    btn.disabled = true;
    fetch('/api/resolve_cards', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({lines: ['1 ' + name], force_foil: false})
    }).then(r => r.json()).then((/** @type {McResolveCardsResponse} */ d) => {
        btn.disabled = false;
        const row = (d.rows || [])[0];
        if (!row || !row.ok) { alert('"' + name + '" not found'); return; }
        quick.value = '';
        bulkRows.push(row);
        renderBulkPreview();
    }).catch(() => { btn.disabled = false; });
}

window.mcActions['open-add-cards'] = function (el) {
    openAddCardsModal(el.getAttribute('data-group-id') || null);
};
