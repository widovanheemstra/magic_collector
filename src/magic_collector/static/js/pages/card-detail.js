/* Card detail page: quantity steppers per binder and finish, add a copy, binder membership.
 * Page data: <script type="application/json" id="card-data"> ({card_id}). */
/* An IIFE: the SPA router re-runs this script on every in-app navigation,
 * and top-level const/let would clash with the previous run. */
(function() {
const CARD_ID = window.mcPageData('card-data').card_id;

function cardStepQty(groupId, finish, delta) {
    const qtyEl = document.getElementById('own-' + groupId + '-' + finish);
    const oldQty = parseInt(qtyEl.textContent) || 0;
    const newQty = Math.max(0, oldQty + delta);
    if (newQty === oldQty) return;
    qtyEl.textContent = newQty;
    updateOwnedTotal();
    fetch('/update_collection_quantity', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ card_id: CARD_ID, quantity: newQty, is_foil: finish, group_id: groupId })
    }).then(r => r.json()).then(d => {
        if (!d.success) { qtyEl.textContent = oldQty; updateOwnedTotal(); return; }
        if ((d.non_foil_qty || 0) + (d.foil_qty || 0) === 0) {
            window.location.reload();
        }
    }).catch(() => { qtyEl.textContent = oldQty; updateOwnedTotal(); });
}

function updateOwnedTotal() {
    const total = document.getElementById('cardOwnedTotal');
    if (!total) return;
    let sum = 0;
    document.querySelectorAll('.mc-own-group').forEach(function(row) {
        const rowId = row.dataset.groupId;
        sum += (parseInt(document.getElementById('own-' + rowId + '-0').textContent) || 0)
             + (parseInt(document.getElementById('own-' + rowId + '-1').textContent) || 0);
    });
    total.textContent = sum;
}

document.querySelectorAll('#ownGroups .mc-step-btn').forEach(function(btn) {
    btn.addEventListener('click', function() {
        const row = btn.closest('.mc-own-group');
        cardStepQty(row.dataset.groupId, parseInt(btn.dataset.finish), parseInt(btn.dataset.delta));
    });
});

const addCopyBtn = document.getElementById('addCopyBtn');
if (addCopyBtn) {
    addCopyBtn.addEventListener('click', function() {
        const groupId = document.getElementById('addToGroup').value;
        const finish = parseInt(document.getElementById('addToFinish').value);
        fetch('/add_to_collection', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ card_id: CARD_ID, quantity: 1, is_foil: finish, group_id: groupId })
        }).then(r => r.json()).then(d => {
            if (d.success) {
                window.location.reload();
            } else {
                alert(d.message);
            }
        });
    });
}

document.querySelectorAll('.mc-binder-pick').forEach(function(box) {
    box.addEventListener('change', function() {
        const groupId = box.dataset.groupId;
        const action = box.checked ? 'add' : 'remove';
        fetch('/collection_groups/' + groupId + '/cards/' + action, {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ card_id: CARD_ID })
        }).then(r => r.json()).then(d => {
            if (!d.success) { box.checked = !box.checked; alert(d.message); }
        }).catch(() => { box.checked = !box.checked; });
    });
});
})();
