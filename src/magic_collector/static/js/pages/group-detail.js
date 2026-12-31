// @ts-check
/* Binder page: filter, quantity steppers, remove from binder, delete binder, tile picker.
 * Page data: <script type="application/json" id="group-data"> ({group_id, collection_url}). */
/* An IIFE: the SPA router re-runs this script on every in-app navigation,
 * and top-level const/let would clash with the previous run. */
(function() {
initTileImagePicker('edit');
const DATA = /** @type {{group_id: number, collection_url: string}} */ (window.mcPageData('group-data'));
const GROUP_ID = DATA.group_id;
const CURR_SYM = window.mcCurrencySymbol();

function filterCards() {
    const q = /** @type {HTMLInputElement} */ (document.getElementById('cardSearch')).value.trim().toLowerCase();
    let shown = 0;
    /** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll('[data-filter-name]')).forEach(function(el) {
        const match = !q || String(el.dataset.filterName).includes(q);
        el.style.display = match ? '' : 'none';
        if (match) shown++;
    });
}

function recalcFoot() {
    const rows = /** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll('[data-card-id]'));
    let qty = 0, unique = 0, value = 0;
    rows.forEach(function(tile) {
        const t0 = document.getElementById('qty-' + tile.dataset.cardId + '-0');
        const t1 = document.getElementById('qty-' + tile.dataset.cardId + '-1');
        const nf = parseInt(String(t0 ? t0.textContent : 0)) || 0;
        const f = parseInt(String(t1 ? t1.textContent : 0)) || 0;
        if (nf + f > 0) unique++;
        qty += nf + f;
        const pNf = parseFloat(String(tile.dataset.priceNf)) || 0;
        const pF = parseFloat(String(tile.dataset.priceF)) || 0;
        value += nf * pNf + f * pF;
    });
    const elQ = document.getElementById('footQty');
    const elU = document.getElementById('footUnique');
    const elV = document.getElementById('footValue');
    if (elQ) elQ.textContent = qty.toLocaleString() + ' cards';
    if (elU) elU.textContent = unique.toLocaleString() + ' unique';
    if (elV) elV.textContent = value ? CURR_SYM + value.toFixed(2) : '';
}

/* Steppers (static/js/quantity-steppers.js), group-scoped; totals follow. */
window.mcQuantitySteppers.bind({ groupId: GROUP_ID, onChange: recalcFoot });

/* Remove from binder: membership only. Ownership stays in My Collection. */
/** @type {NodeListOf<HTMLElement>} */ (document.querySelectorAll('[data-remove-binder-card]')).forEach(function(btn) {
    btn.addEventListener('click', function(e) {
        e.preventDefault();
        e.stopPropagation();
        const cardId = btn.dataset.removeBinderCard;
        fetch('/collection_groups/' + GROUP_ID + '/cards/remove', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ card_id: cardId })
        }).then(r => r.json()).then((/** @type {McMessageResponse} */ d) => {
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
            .then((/** @type {McMessageResponse} */ d) => {
                if (d.success) (window.spaNavigate || (u => location.href = u))(DATA.collection_url);
                else alert(d.message);
            });
    });
}

window.mcActions['filter-binder-cards'] = () => filterCards();
})();
