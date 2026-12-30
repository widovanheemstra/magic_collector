/* Quantity steppers on card tiles and list rows (`.mc-step-btn`), shared by the
 * binder page and My Collection (owned cards).
 *
 *   window.mcQuantitySteppers.bind({ groupId, onChange })
 *
 * groupId   optional binder id sent with /update_collection_quantity (null = the pool)
 * onChange  optional callback after every optimistic change (e.g. recompute totals)
 *
 * A step changes the shown quantity, badge and line value at once, then
 * persists the exact quantity; on failure the old quantity comes back. */
(function () {
    'use strict';

    function bind(options) {
        const opts = options || {};
        const groupId = opts.groupId == null ? null : opts.groupId;
        const onChange = opts.onChange || function () {};
        const currSym = window.mcCurrencySymbol();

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
                if (valueEl) valueEl.textContent = total ? currSym + total.toFixed(2) : '';
                onChange();
                if (nf + f === 0) {
                    const wrap = tile || qtyEl.closest('.mc-card-tile, tr');
                    if (wrap) wrap.style.opacity = '0.25';
                }
            }

            if (newQty === oldQty) return;
            apply(newQty);

            const body = { card_id: cardId, quantity: newQty, is_foil: finish };
            if (groupId !== null) body.group_id = groupId;
            fetch('/update_collection_quantity', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(body)
            }).then(r => r.json()).then(d => {
                if (!d.success) apply(oldQty);
            }).catch(() => apply(oldQty));
        }

        document.querySelectorAll('.mc-step-btn').forEach(function (btn) {
            btn.addEventListener('click', function (e) {
                e.stopPropagation();
                const row = btn.closest('[data-card-id]');
                stepQty(row.dataset.cardId, parseInt(btn.dataset.finish), parseInt(btn.dataset.delta));
            });
        });
    }

    window.mcQuantitySteppers = { bind: bind };
})();
