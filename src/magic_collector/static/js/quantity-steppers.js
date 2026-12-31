// @ts-check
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

    /** @param {McQuantitySteppersOptions} [options] */
    function bind(options) {
        const opts = options || {};
        const groupId = opts.groupId == null ? null : opts.groupId;
        const onChange = opts.onChange || function () {};
        const currSym = window.mcCurrencySymbol();

        /** @param {string} cardId @param {number} finish 0 = non-foil, 1 = foil @param {number} delta */
        function stepQty(cardId, finish, delta) {
            const qtyEl = /** @type {HTMLElement} */ (document.getElementById('qty-' + cardId + '-' + finish));
            const oldQty = parseInt(qtyEl.textContent || '') || 0;
            const newQty = Math.max(0, oldQty + delta);

            const tile = /** @type {HTMLElement | null} */ (document.querySelector('[data-card-id="' + cardId + '"]'));
            const priceNf = parseFloat(String(tile ? tile.dataset.priceNf : 0)) || 0;
            const priceF = parseFloat(String(tile ? tile.dataset.priceF : 0)) || 0;

            /** @param {number} qty */
            function apply(qty) {
                qtyEl.textContent = String(qty);
                const badge = document.getElementById('badge-' + cardId + '-' + finish);
                if (badge) badge.textContent = qty + '×';
                if (qty === 0 && finish === 0) { if (badge) badge.style.display = 'none'; }
                if (qty === 0 && finish === 1 && badge) badge.textContent = '';
                const t0 = document.getElementById('qty-' + cardId + '-0');
                const t1 = document.getElementById('qty-' + cardId + '-1');
                const nf = parseInt(String(t0 ? t0.textContent : 0)) || 0;
                const f = parseInt(String(t1 ? t1.textContent : 0)) || 0;
                const total = nf * priceNf + f * priceF;
                const valueEl = document.getElementById('value-' + cardId);
                if (valueEl) valueEl.textContent = total ? currSym + total.toFixed(2) : '';
                onChange();
                if (nf + f === 0) {
                    const wrap = tile || /** @type {HTMLElement | null} */ (qtyEl.closest('.mc-card-tile, tr'));
                    if (wrap) wrap.style.opacity = '0.25';
                }
            }

            if (newQty === oldQty) return;
            apply(newQty);

            /** @type {{card_id: string, quantity: number, is_foil: number, group_id?: number | string}} */
            const body = { card_id: cardId, quantity: newQty, is_foil: finish };
            if (groupId !== null) body.group_id = groupId;
            fetch('/update_collection_quantity', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(body)
            }).then(r => r.json()).then(d => {
                if (!d.success) apply(oldQty);
            }).catch(() => apply(oldQty));
        }

        document.querySelectorAll('.mc-step-btn').forEach(function (el) {
            const btn = /** @type {HTMLElement} */ (el);
            btn.addEventListener('click', function (e) {
                e.stopPropagation();
                const row = /** @type {HTMLElement} */ (btn.closest('[data-card-id]'));
                stepQty(String(row.dataset.cardId), parseInt(String(btn.dataset.finish)), parseInt(String(btn.dataset.delta)));
            });
        });
    }

    window.mcQuantitySteppers = { bind: bind };
})();
