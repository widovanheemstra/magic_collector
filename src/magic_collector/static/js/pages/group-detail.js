/* Binder page: filter, quantity steppers, remove from binder, delete binder, tile picker.
 * Page data: <script type="application/json" id="group-data"> ({group_id, collection_url}). */
/* An IIFE: the SPA router re-runs this script on every in-app navigation,
 * and top-level const/let would clash with the previous run. */
(function() {
initTileImagePicker('edit');
const DATA = window.mcPageData('group-data');
const GROUP_ID = DATA.group_id;
const CURR_SYM = window.mcCurrencySymbol();

function filterCards() {
    const q = document.getElementById('cardSearch').value.trim().toLowerCase();
    let shown = 0;
    document.querySelectorAll('[data-filter-name]').forEach(function(el) {
        const match = !q || el.dataset.filterName.includes(q);
        el.style.display = match ? '' : 'none';
        if (match) shown++;
    });
}

/* Steppers: optimistic +/- on the live group totals, persisted via
   /update_collection_quantity (group-scoped). */
function stepQty(cardId, finish, delta) {
    const qtyEl = document.getElementById('qty-' + cardId + '-' + finish);
    const oldQty = parseInt(qtyEl.textContent) || 0;
    const newQty = Math.max(0, oldQty + delta);

    const tile = document.querySelector('[data-card-id="' + cardId + '"]');
    const priceNf = parseFloat(tile ? tile.dataset.priceNf : 0) || 0;
    const priceF = parseFloat(tile ? tile.dataset.priceF : 0) || 0;

    function apply(qty) {
        qtyEl.textContent = qty;
        const badge = document.getElementById('badge-' + cardId + '-' + finish);
        if (badge) badge.textContent = qty + '×';
        if (qty === 0 && finish === 0) { if (badge) badge.style.display = 'none'; }
        if (qty === 0 && finish === 1 && badge) badge.textContent = '';
        const t0 = document.getElementById('qty-' + cardId + '-0');
        const t1 = document.getElementById('qty-' + cardId + '-1');
        const nf = parseInt(t0 ? t0.textContent : 0) || 0;
        const f = parseInt(t1 ? t1.textContent : 0) || 0;
        const total = nf * priceNf + f * priceF;
        const valueEl = document.getElementById('value-' + cardId);
        const footValue = document.getElementById('footValue');
        if (valueEl) valueEl.textContent = total ? CURR_SYM + total.toFixed(2) : '';
        recalcFoot();
        if (nf + f === 0) {
            const wrap = tile || qtyEl.closest('.mc-card-tile, tr');
            if (wrap) wrap.style.opacity = '0.25';
        }
    }

    if (newQty === oldQty) return;
    apply(newQty);

    fetch('/update_collection_quantity', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ card_id: cardId, quantity: newQty, is_foil: finish, group_id: GROUP_ID })
    }).then(r => r.json()).then(d => {
        if (!d.success) { apply(oldQty); return; }
        /* Server confirms; keep the optimistic value but resync badge text with real value. */
    }).catch(() => apply(oldQty));
}

function recalcFoot() {
    const rows = document.querySelectorAll('[data-card-id]');
    let qty = 0, unique = 0, value = 0;
    rows.forEach(function(tile) {
        const t0 = document.getElementById('qty-' + tile.dataset.cardId + '-0');
        const t1 = document.getElementById('qty-' + tile.dataset.cardId + '-1');
        const nf = parseInt(t0 ? t0.textContent : 0) || 0;
        const f = parseInt(t1 ? t1.textContent : 0) || 0;
        if (nf + f > 0) unique++;
        qty += nf + f;
        const pNf = parseFloat(tile.dataset.priceNf) || 0;
        const pF = parseFloat(tile.dataset.priceF) || 0;
        value += nf * pNf + f * pF;
    });
    const elQ = document.getElementById('footQty');
    const elU = document.getElementById('footUnique');
    const elV = document.getElementById('footValue');
    if (elQ) elQ.textContent = qty.toLocaleString() + ' cards';
    if (elU) elU.textContent = unique.toLocaleString() + ' unique';
    if (elV) elV.textContent = value ? CURR_SYM + value.toFixed(2) : '';
}

document.querySelectorAll('.mc-step-btn').forEach(function(btn) {
    btn.addEventListener('click', function(e) {
        e.stopPropagation();
        const row = btn.closest('[data-card-id]');
        stepQty(row.dataset.cardId, parseInt(btn.dataset.finish), parseInt(btn.dataset.delta));
    });
});

/* Remove from binder: membership only. Ownership stays in My Collection. */
document.querySelectorAll('[data-remove-binder-card]').forEach(function(btn) {
    btn.addEventListener('click', function(e) {
        e.preventDefault();
        e.stopPropagation();
        const cardId = btn.dataset.removeBinderCard;
        fetch('/collection_groups/' + GROUP_ID + '/cards/remove', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ card_id: cardId })
        }).then(r => r.json()).then(d => {
            if (!d.success) { alert(d.message); return; }
            const wrap = btn.closest('[data-card-id], tr');
            if (wrap) wrap.remove();
            recalcFoot();
        }).catch(() => alert('Could not remove from binder'));
    });
});

const deleteBtn = document.getElementById('confirmDeleteGroup');
if (deleteBtn) {
    deleteBtn.addEventListener('click', function() {
        fetch('/collection_groups/' + GROUP_ID + '/delete', { method: 'POST' })
            .then(r => r.json())
            .then(d => {
                if (d.success) (window.spaNavigate || (u => location.href = u))(DATA.collection_url);
                else alert(d.message);
            });
    });
}

window.mcActions['filter-binder-cards'] = () => filterCards();
})();
