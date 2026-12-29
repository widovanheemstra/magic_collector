/* Deck builder: header, inline card tables, add search, advanced search, paste list,
 * draft decks and the leave-page guard.
 * Page data: <script type="application/json" id="deck-data"> (id, is_new, name, description, format, image_url). */
/* An IIFE: the SPA router re-runs this script on every in-app navigation,
 * and top-level const/let would clash with the previous run (every button
 * on the page would lose its handler). */
(function() {
const DATA = window.mcPageData('deck-data');
let DECK_ID = DATA.id;
let isNewDeck = !!DATA.is_new;
let DECK_NAME = DATA.name;
let deckDirty = isNewDeck;
let pendingRename = null;
let draftMeta = {
    description: DATA.description || '',
    format: DATA.format || '',
    image_url: DATA.image_url || ''
};
let draftCards = {};
const CURR_SYM = window.mcCurrencySymbol();

/* Autocomplete options for the add-search, same source as the sidebar. */
fetch('/api/card_names')
    .then(r => r.json())
    .then(d => {
        const dl = document.getElementById('deckCardList');
        (d.names || []).forEach(n => {
            const opt = document.createElement('option');
            opt.value = n;
            dl.appendChild(opt);
        });
    })
    .catch(() => {});

const esc = window.esc;

function formatMoney(v) { return v > 0 ? CURR_SYM + v.toFixed(2) : ''; }

function updateSaveState() {
    const status = document.getElementById('deckSaveStatus');
    if (status) status.textContent = deckDirty ? (isNewDeck ? 'Not saved' : 'Unsaved changes') : 'Saved';
}
function markDirty() {
    deckDirty = true;
    updateSaveState();
}
function draftTotals() {
    let main = 0, side = 0;
    Object.keys(draftCards).forEach(function(k) {
        const c = draftCards[k];
        if (c.is_sideboard) side += c.quantity; else main += c.quantity;
    });
    return {main: main, side: side};
}
function draftRowHtml(c) {
    const own = c.own ? 'Have ' + c.own : 'Missing';
    return '<div class="mc-db-row" data-name="' + esc(c.name) + '" data-side="' + (c.is_sideboard ? '1' : '0') +
        '" data-qty="' + c.quantity + '">' +
        '<span class="mc-db-row-qty">' + c.quantity + '</span>' +
        '<span class="mc-db-row-name" title="' + esc(c.name) + '">' + esc(c.name) + '</span>' +
        '<span class="mc-db-row-cost">' + manaPips(c.mana_cost || '') + '</span>' +
        '<span class="mc-db-row-own">' + esc(own) + '</span>' +
        '<span class="mc-db-row-actions">' +
            '<button type="button" class="mc-icobtn" data-act="minus" title="One fewer">−</button>' +
            '<button type="button" class="mc-icobtn" data-act="plus" title="One more">+</button>' +
            '<button type="button" class="mc-icobtn" data-act="move" title="Move to ' +
                (c.is_sideboard ? 'main deck' : 'sideboard') + '">⇄</button>' +
            '<button type="button" class="mc-icobtn" data-act="remove" title="Remove">×</button>' +
        '</span></div>';
}
function renderDraftRows() {
    ['tab-main', 'tab-side'].forEach(function(panelId) {
        const panel = document.getElementById(panelId);
        if (!panel) return;
        const isSide = panelId === 'tab-side';
        const rows = Object.values(draftCards)
            .filter(c => !!c.is_sideboard === isSide)
            .sort((a, b) => a.name.localeCompare(b.name));
        panel.innerHTML = rows.length
            ? rows.map(draftRowHtml).join('')
            : '<p class="mc-muted small">' + (isSide
                ? 'No cards in the sideboard yet.'
                : 'No cards in the main deck yet. Search on the left to add one.') + '</p>';
    });
}
function setDraftCard(name, quantity, side, move, meta) {
    const sideKey = String(side);
    const key = sideKey + '|' + name;
    const existing = draftCards[key] || {};
    draftCards[key] = {
        name: name,
        quantity: Number(quantity) || 0,
        is_sideboard: sideKey === '1',
        mana_cost: (meta && meta.mana_cost) || existing.mana_cost || '',
        own: (meta && meta.own != null) ? meta.own : (existing.own || 0)
    };
    if (draftCards[key].quantity <= 0) delete draftCards[key];
    if (move) {
        const otherKey = (sideKey === '1' ? '0' : '1') + '|' + name;
        delete draftCards[otherKey];
    }
}
function deckPost(name, quantity, side, move, meta) {
    if (isNewDeck) {
        setDraftCard(name, quantity, side, move, meta);
        const totals = draftTotals();
        return Promise.resolve({
            success: true, main_total: totals.main, side_total: totals.side, value: 0,
            message: 'Draft updated'
        });
    }
    return fetch('/deck/' + DECK_ID + '/cards', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({name: name, quantity: quantity, is_sideboard: side === '1', move: !!move})
    }).then(r => r.json());
}

function renderWarningItems(list, items) {
    if (!list) return;
    list.innerHTML = (items || []).map(w => '<li>' + esc(w) + '</li>').join('');
}

function refreshDeckWarnings() {
    if (isNewDeck) return;
    fetch('/api/deck/' + DECK_ID + '/warnings')
        .then(r => r.json())
        .then(d => {
            const items = d.warnings || [];
            const block = document.getElementById('deckWarningsBlock');
            renderWarningItems(document.getElementById('deckWarningsList'), items);
            if (block) block.hidden = items.length === 0;
        })
        .catch(() => {});
}

function previewFormatWarnings(format) {
    const list = document.getElementById('formatWarningPreview');
    if (!list) return;
    if (isNewDeck) { list.hidden = true; list.innerHTML = ''; return; }
    fetch('/api/deck/' + DECK_ID + '/warnings?format=' + encodeURIComponent(format || ''))
        .then(r => r.json())
        .then(d => {
            const items = d.warnings || [];
            renderWarningItems(list, items);
            list.hidden = items.length === 0;
        })
        .catch(() => {});
}

function updateDeckTotals(d) {
    const main = parseInt(d.main_total) || 0;
    const side = parseInt(d.side_total) || 0;
    const mainTab = document.getElementById('mainTabLabel');
    const sideTab = document.getElementById('sideTabLabel');
    if (mainTab) mainTab.textContent = 'Main · ' + main;
    if (sideTab) sideTab.textContent = 'Sideboard · ' + side;
}

/* ── Left add-search panel ────────────────────────────────────────────── */
const addInput = document.getElementById('deckAddSearch');
const addResultsBox = document.getElementById('deckAddResults');
let searchTimer = null;

function activeScope() {
    const el = document.querySelector('.mc-db-add .mc-seg-opt.is-active');
    return el ? el.dataset.scope : 'owned_first';
}
function doDeckAddSearch() {
    const q = addInput.value.trim();
    if (q.length < 2) { addResultsBox.innerHTML = ''; return; }
    fetch('/api/card_search?q=' + encodeURIComponent(q) + '&scope=' + activeScope())
        .then(r => r.json())
        .then(d => renderAddResults(d.results || []))
        .catch(() => { addResultsBox.innerHTML = '<p class="mc-db-results-empty">Search failed.</p>'; });
}
const manaPips = window.mcManaPipsHtml;
function resultsHtml(list) {
    return list.map(r => {
        const own = r.own ? 'Have ' + r.own : 'Missing';
        const img = r.image
            ? '<img class="mc-db-result-img" src="' + esc(r.image) + '" alt="" loading="lazy">'
            : '<span class="mc-db-result-img"></span>';
        return '<div class="mc-db-result" data-name="' + esc(r.name) + '" data-mana-cost="' + esc(r.mana_cost || '') + '" data-own="' + (r.own || 0) + '">' +
            '<div class="mc-db-result-main">' + img +
                '<div class="mc-db-result-info">' +
                    '<span class="mc-db-result-name-cell">' + esc(r.name) + '</span>' +
                    '<span class="mc-db-result-cost">' + manaPips(r.mana_cost) + '</span>' +
                '</div>' +
                '<span class="mc-db-result-own">' + esc(own) + '</span>' +
            '</div>' +
            '<div class="mc-db-result-acts">' +
                '<button type="button" class="mc-tag-btn" data-side="0">+ Main</button>' +
                '<button type="button" class="mc-tag-btn" data-side="1">+ Side</button>' +
            '</div>' +
        '</div>';
    }).join('');
}
function renderAddResults(list) {
    if (!list.length) { addResultsBox.innerHTML = '<p class="mc-db-results-empty">No matches.</p>'; return; }
    addResultsBox.innerHTML = resultsHtml(list);
}

addInput.addEventListener('input', function() {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(doDeckAddSearch, 180);
});

document.querySelectorAll('.mc-db-add .mc-seg-opt').forEach(btn => {
    btn.addEventListener('click', function() {
        document.querySelectorAll('.mc-db-add .mc-seg-opt').forEach(b => b.classList.toggle('is-active', b === this));
        if (addInput.value.trim().length >= 2) doDeckAddSearch();
    });
});

function bindAddResults(container) {
    container.addEventListener('click', function(e) {
        const btn = e.target.closest('[data-side]');
        if (!btn) return;
        const row = btn.closest('[data-name]');
        if (!row) return;
        btn.disabled = true;
        const meta = {
            mana_cost: row.dataset.manaCost || '',
            own: parseInt(row.dataset.own || '0', 10) || 0
        };
        deckPost(row.dataset.name, 1, btn.dataset.side, false, meta).then(d => {
            if (d.success) {
                if (isNewDeck) {
                    renderDraftRows();
                    updateDeckTotals(d);
                    markDirty();
                    btn.disabled = false;
                } else {
                    markDirty();
                    location.reload();
                }
            } else { alert(d.message); btn.disabled = false; }
        }).catch(() => { btn.disabled = false; alert('Add failed'); });
    });
}
bindAddResults(addResultsBox);

/* ── Advanced search panel ────────────────────────────────────────────── */
const advForm = document.getElementById('deckAdvancedForm');
const advResults = document.getElementById('deckAdvancedResults');
const advMeta = document.getElementById('deckAdvancedMeta');
bindAddResults(advResults);

if (window.mcAdvancedSearch) window.mcAdvancedSearch.init(advForm);
advForm.addEventListener('mc-search-reset', function() {
    advMeta.textContent = '';
    advResults.innerHTML = '';
});

function advancedResultsHtml(list) {
    return list.map(r => {
        const own = r.own ? 'Have ' + r.own : 'Missing';
        const img = r.image
            ? '<img class="mc-adv-card-img" src="' + esc(r.image) + '" alt="" loading="lazy">'
            : '<span class="mc-adv-card-img"></span>';
        const text = esc(r.oracle_text || '').replace(/\n/g, '<br>');
        const abilities = (r.abilities || []).length
            ? '<div class="mc-adv-card-abilities">' + esc(r.abilities.join(' · ')) + '</div>'
            : '';
        return '<div class="mc-adv-card" data-name="' + esc(r.name) + '" data-mana-cost="' + esc(r.mana_cost || '') + '" data-own="' + (r.own || 0) + '">' +
            '<div class="mc-adv-card-top">' + img +
                '<div class="mc-adv-card-info">' +
                    '<span class="mc-db-result-name-cell">' + esc(r.name) + '</span>' +
                    '<span class="mc-adv-card-type">' + esc(r.type_line || '') + '</span>' +
                    '<span class="mc-db-result-cost">' + manaPips(r.mana_cost) + '</span>' +
                    '<span class="mc-db-result-own">' + esc(own) + '</span>' +
                '</div>' +
            '</div>' +
            (text ? '<p class="mc-adv-card-text">' + text + '</p>' : '') +
            abilities +
            '<div class="mc-db-result-acts">' +
                '<button type="button" class="mc-tag-btn" data-side="0">+ Main</button>' +
                '<button type="button" class="mc-tag-btn" data-side="1">+ Side</button>' +
            '</div>' +
        '</div>';
    }).join('');
}

advForm.addEventListener('submit', function(e) {
    e.preventDefault();
    const params = new URLSearchParams(new FormData(advForm));
    fetch('/api/deck_advanced_search?' + params.toString())
        .then(r => r.json())
        .then(d => {
            const list = d.results || [];
            advMeta.textContent = d.total_results != null
                ? d.total_results + ' result' + (d.total_results === 1 ? '' : 's') + ' · via ' + d.engine
                : '';
            advResults.innerHTML = list.length
                ? advancedResultsHtml(list)
                : '<p class="mc-db-results-empty">No matches.</p>';
        })
        .catch(() => { advResults.innerHTML = '<p class="mc-db-results-empty">Search failed.</p>'; });
});

/* ── Click-to-rename deck title ───────────────────────────────────────── */
const deckTitle = document.getElementById('deckTitle');
let titleEditing = false;
function startRenameDeck() {
    if (titleEditing) return;
    titleEditing = true;
    const originalName = DECK_NAME;
    const input = document.createElement('input');
    input.type = 'text';
    input.className = 'mc-db-title mc-db-title-input';
    input.value = DECK_NAME;
    input.setAttribute('aria-label', 'Deck name');
    deckTitle.hidden = true;
    deckTitle.parentNode.insertBefore(input, deckTitle);
    input.focus();
    input.select();
    let finished = false;
    function finish(save) {
        if (finished) return;
        finished = true;
        const newName = input.value.trim();
        input.remove();
        deckTitle.hidden = false;
        titleEditing = false;
        if (!save || !newName || newName === originalName) {
            deckTitle.textContent = originalName;
            return;
        }
        DECK_NAME = newName;
        pendingRename = newName;
        deckTitle.textContent = newName;
        document.title = newName + ' - Magic Collector';
        markDirty();
    }
    input.addEventListener('blur', function() { finish(true); });
    input.addEventListener('keydown', function(e) {
        if (e.key === 'Enter') { e.preventDefault(); input.blur(); }
        else if (e.key === 'Escape') { e.preventDefault(); finish(false); }
    });
}
deckTitle.addEventListener('click', startRenameDeck);
deckTitle.addEventListener('keydown', function(e) {
    if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); startRenameDeck(); }
});

/* ── Tabs: Main / Sideboard ───────────────────────────────────────────── */
document.querySelectorAll('.mc-db-tab').forEach(tab => {
    tab.addEventListener('click', function() {
        document.querySelectorAll('.mc-db-tab').forEach(t => t.classList.toggle('is-active', t === this));
        document.getElementById('tab-main').hidden = this.dataset.tab !== 'main';
        document.getElementById('tab-side').hidden = this.dataset.tab !== 'side';
    });
});

/* ── Row controls: steppers + move + remove ───────────────────────────── */
['tab-main', 'tab-side'].forEach(function(panelId) {
    const panel = document.getElementById(panelId);
    if (!panel) return;
    panel.addEventListener('click', function(e) {
        const btn = e.target.closest('button');
        if (!btn) return;
        e.stopPropagation();
        const row = btn.closest('.mc-db-row');
        const name = row.dataset.name;
        const side = row.dataset.side;
        const act = btn.dataset.act;
        const qty = parseInt(row.dataset.qty) || 0;

        if (act === 'minus' || act === 'plus') {
            const newQty = Math.max(0, qty + (act === 'plus' ? 1 : -1));
            if (newQty === qty) return;
            btn.disabled = true;
            deckPost(name, newQty, side).then(d => {
                if (d.success) {
                    row.dataset.qty = newQty;
                    row.querySelector('.mc-db-row-qty').textContent = newQty;
                    updateDeckTotals(d);
                    if (newQty === 0) {
                        if (isNewDeck) renderDraftRows(); else row.remove();
                    }
                    refreshDeckWarnings();
                    markDirty();
                } else alert(d.message);
                btn.disabled = false;
            }).catch(() => location.reload());
            return;
        }
        if (act === 'move') {
            btn.disabled = true;
            deckPost(name, qty, side === '1' ? '0' : '1', true)
                .then(d => {
                    if (d.success) {
                        if (isNewDeck) { renderDraftRows(); updateDeckTotals(d); markDirty(); }
                        else { markDirty(); location.reload(); }
                    } else alert(d.message);
                })
                .catch(() => alert('Move failed'));
            return;
        }
        if (act === 'remove') {
            btn.disabled = true;
            deckPost(name, 0, side).then(d => {
                if (d.success) {
                    if (isNewDeck) renderDraftRows(); else row.remove();
                    updateDeckTotals(d);
                    refreshDeckWarnings();
                    markDirty();
                }
                else alert(d.message);
                btn.disabled = false;
            }).catch(() => alert('Remove failed'));
            return;
        }
    });
});

/* ── Show missing only ────────────────────────────────────────────────── */
const showMissingBtn = document.getElementById('showMissingBtn');
if (showMissingBtn) {
    let hidingOwned = false;
    showMissingBtn.addEventListener('click', function() {
        hidingOwned = !hidingOwned;
        document.querySelectorAll('.mc-db-list-panel').forEach(p => p.classList.toggle('show-missing-only', hidingOwned));
        this.textContent = hidingOwned ? 'Show all' : 'Show missing only';
    });
}

/* ── Export list ──────────────────────────────────────────────────────── */
document.getElementById('exportListBtn').addEventListener('click', function() {
    const lines = ['// ' + DECK_NAME, ''];
    const mainRows = document.querySelectorAll('#tab-main .mc-db-row');
    const sideRows = document.querySelectorAll('#tab-side .mc-db-row');
    if (mainRows.length) {
        lines.push('// Main deck');
        mainRows.forEach(r => lines.push(r.dataset.qty + ' ' + r.dataset.name));
    }
    if (sideRows.length) {
        lines.push(''); lines.push('// Sideboard');
        sideRows.forEach(r => lines.push(r.dataset.qty + ' ' + r.dataset.name));
    }
    if (!mainRows.length && !sideRows.length) { alert('This deck has no cards to export.'); return; }
    const blob = new Blob([lines.join('\n')], {type: 'text/plain'});
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = (DECK_NAME.replace(/[^a-z0-9]+/gi, '-').replace(/^-+|-+$/g, '') || 'deck') + '.txt';
    document.body.appendChild(a);
    a.click();
    a.remove();
});

/* ── Add whole deck to a collection binder ────────────────────────────── */
document.getElementById('addToCollectionItem').addEventListener('click', function() {
    const item = this;
    if (isNewDeck) { alert('Save the deck first to add it to your collection.'); return; }
    item.disabled = true;
    fetch('/deck/' + DECK_ID + '/add_to_collection', {method: 'POST'})
        .then(r => r.json())
        .then(d => {
            if (d.success) (window.spaNavigate || (u => { location.href = u; }))('/collection/' + d.group_id);
            else alert(d.message);
            item.disabled = false;
        })
        .catch(() => { item.disabled = false; alert('Failed to add deck to collection'); });
});

/* ── Empty deck ───────────────────────────────────────────────────────── */
document.getElementById('confirmEmptyDeck').addEventListener('click', function() {
    if (isNewDeck) {
        draftCards = {};
        renderDraftRows();
        updateDeckTotals({main_total: 0, side_total: 0});
        markDirty();
        const modal = bootstrap.Modal.getInstance(document.getElementById('emptyDeckModal'));
        if (modal) modal.hide();
        return;
    }
    fetch('/deck/' + DECK_ID + '/clear', {method: 'POST'})
        .then(r => r.json())
        .then(d => {
            if (d.success) {
                deckDirty = false;
                (window.spaNavigate || (u => { location.href = u; }))('/deck/' + DECK_ID);
            } else alert(d.message);
        })
        .catch(() => alert('Failed to empty deck'));
});

/* ── Delete deck ──────────────────────────────────────────────────────── */
document.getElementById('confirmDeleteDeck').addEventListener('click', function() {
    if (isNewDeck) {
        isNewDeck = false;
        deckDirty = false;
        (window.spaNavigate || (u => { location.href = u; }))('/decks');
        return;
    }
    fetch('/delete_deck', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({deck_id: DECK_ID})
    }).then(r => r.json()).then(d => {
        if (d.success) {
            deckDirty = false;
            (window.spaNavigate || (u => { location.href = u; }))('/decks');
        } else alert(d.message);
    }).catch(() => alert('Failed to delete deck'));
});

/* ── Edit deck: metadata-only save via fetch (keeps the modal from
 *    dumping the JSON response as a page). */
const editFormatSelect = document.querySelector('#editDeckModal select[name="format"]');
if (editFormatSelect) {
    editFormatSelect.addEventListener('change', function() {
        previewFormatWarnings(this.value);
    });
}

document.getElementById('editDeckForm').addEventListener('submit', function(e) {
    e.preventDefault();
    const btn = document.getElementById('editSaveBtn');
    btn.disabled = true;
    if (isNewDeck) {
        const fd = new FormData(this);
        DECK_NAME = (fd.get('name') || '').trim() || 'Untitled deck';
        draftMeta.description = fd.get('description') || '';
        draftMeta.format = fd.get('format') || '';
        draftMeta.image_url = fd.get('image_url') || '';
        deckTitle.textContent = DECK_NAME;
        document.title = DECK_NAME + ' - Magic Collector';
        const meta = document.querySelector('.mc-db-meta');
        if (meta) meta.textContent = (draftMeta.format ? draftMeta.format + ' · ' : '') + '0 cards';
        const modal = bootstrap.Modal.getInstance(document.getElementById('editDeckModal'));
        if (modal) modal.hide();
        markDirty();
        btn.disabled = false;
        return;
    }
    fetch('/update_deck', {method: 'POST', body: new FormData(this)})
        .then(r => r.json())
        .then(d => {
            if (d.success) {
                const modal = bootstrap.Modal.getInstance(document.getElementById('editDeckModal'));
                if (modal) modal.hide();
                deckDirty = false;
                updateSaveState();
                (window.spaNavigate || (u => { location.href = u; }))('/deck/' + DECK_ID);
            } else { alert(d.message); btn.disabled = false; }
        })
        .catch(() => { btn.disabled = false; alert('Failed to save deck'); });
});

/* ── Paste list: full resync via /update_deck, then reopen with missing highlight. */
function parsePastedCards(text, side) {
    String(text || '').split(/\r?\n/).forEach(function(line) {
        line = line.trim();
        if (!line || line.startsWith('//')) return;
        let qty = 1, name = line;
        const m = line.match(/^(\d+)\s+(.+)$/);
        if (m) { qty = parseInt(m[1], 10); name = m[2].trim(); }
        name = name.replace(/\s+\([^)]+\)\s*\d*$/, '').trim();
        if (name) setDraftCard(name, qty, side, false, null);
    });
}
document.getElementById('pasteForm').addEventListener('submit', function(e) {
    e.preventDefault();
    const btn = document.getElementById('pasteSaveBtn');
    btn.disabled = true;
    if (isNewDeck) {
        const fd = new FormData(this);
        parsePastedCards(fd.get('main_deck_text'), '0');
        parsePastedCards(fd.get('sideboard_text'), '1');
        renderDraftRows();
        const totals = draftTotals();
        updateDeckTotals({main_total: totals.main, side_total: totals.side});
        markDirty();
        const modal = bootstrap.Modal.getInstance(document.getElementById('pasteListModal'));
        if (modal) modal.hide();
        btn.disabled = false;
        return;
    }
    fetch('/update_deck', {method: 'POST', body: new FormData(this)})
        .then(r => r.json())
        .then(d => {
            if (d.success) {
                const missing = (d.missing_cards || []);
                const missingStr = missing.length ? '?missing=' + encodeURIComponent(missing.join('|')) : '';
                (window.spaNavigate || (u => { location.href = u; }))('/deck/' + DECK_ID + missingStr);
            } else {
                alert(d.message);
                btn.disabled = false;
            }
        })
        .catch(() => { btn.disabled = false; alert('Failed to save list'); });
});

/* ── Save deck + leave-page guard ─────────────────────────────────────── */
function saveDeck() {
    if (isNewDeck) {
        const cards = Object.values(draftCards).map(function(c) {
            return {name: c.name, quantity: c.quantity, is_sideboard: c.is_sideboard};
        });
        return fetch('/api/deck/save_draft', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({
                name: DECK_NAME,
                description: draftMeta.description,
                format: draftMeta.format,
                image_url: draftMeta.image_url,
                cards: cards
            })
        }).then(r => r.json()).then(function(d) {
            if (!d.success) { alert(d.message || 'Failed to save deck'); return false; }
            DECK_ID = d.deck_id;
            isNewDeck = false;
            deckDirty = false;
            pendingRename = null;
            if (window.history && history.replaceState) {
                history.replaceState({}, '', '/deck/' + DECK_ID);
            }
            const hiddenId = document.querySelector('#editDeckForm input[name="deck_id"]');
            if (hiddenId) hiddenId.value = DECK_ID;
            updateSaveState();
            return true;
        }).catch(function() { alert('Failed to save deck'); return false; });
    }
    if (!deckDirty) return Promise.resolve(true);
    const finish = function() {
        deckDirty = false;
        pendingRename = null;
        updateSaveState();
        return true;
    };
    if (pendingRename) {
        return fetch('/api/deck/' + DECK_ID + '/rename', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({name: DECK_NAME})
        }).then(r => r.json()).then(function(d) {
            if (!d.success) { alert(d.message || 'Rename failed'); return false; }
            return finish();
        }).catch(function() { alert('Rename failed'); return false; });
    }
    return Promise.resolve(finish());
}

document.getElementById('saveDeckBtn').addEventListener('click', function() {
    const btn = this;
    btn.disabled = true;
    Promise.resolve(saveDeck()).then(function() { btn.disabled = false; });
});

window.mcNavigationGuard = {
    isDirty: function() { return isNewDeck || deckDirty; },
    message: function() {
        return isNewDeck
            ? 'This new deck has not been saved yet. Save it before leaving?'
            : 'Save the last changes to this deck before leaving?';
    },
    save: saveDeck,
    discard: function() {
        deckDirty = false;
        updateSaveState();
    }
};
updateSaveState();
})();
