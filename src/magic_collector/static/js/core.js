/* Shared page behaviour loaded once by base.html (DOM-bound; see docs/dev/frontend.md).
 *
 * - data-action delegation: an element with data-action="name" (click),
 *   data-input-action (input) or data-change-action (change) calls
 *   window.mcActions[name](element, event). Page scripts register their
 *   actions there, so markup needs no inline on* handlers (strict CSP).
 * - Lucide icons, the tile image picker, quick find and the card hover popup.
 */
(function () {
    'use strict';
    window.mcActions = window.mcActions || {};

    function dispatch(attr, e) {
        var el = e.target.closest ? e.target.closest('[' + attr + ']') : null;
        if (!el) return;
        var fn = window.mcActions[el.getAttribute(attr)];
        if (typeof fn === 'function') fn(el, e);
    }
    document.addEventListener('click', function (e) { dispatch('data-action', e); });
    document.addEventListener('input', function (e) { dispatch('data-input-action', e); });
    document.addEventListener('change', function (e) { dispatch('data-change-action', e); });
})();

/* The display currency symbol ($ or €), from <body data-currency-symbol>. */
function mcCurrencySymbol() {
    return (document.body && document.body.getAttribute('data-currency-symbol')) || '';
}
window.mcCurrencySymbol = mcCurrencySymbol;

/* Run fn now if the page has loaded, else on DOMContentLoaded. Page scripts
 * use it so they work both on a full load and after an SPA content swap. */
function mcReady(fn) {
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', fn);
    else fn();
}

/* ── Values that used to be inline style attributes ─────────────────
 * The strict CSP (style-src 'self') forbids inline style attributes, so the
 * server renders data-* values and this applies them through CSSOM:
 *   data-bg="<url>"        -> background-image
 *   data-pct-width="<n>"   -> width: n%
 *   data-pct-height="<n>"  -> height: n%
 * Called on load and after every SPA content swap. */
function mcApplyInlineStyles(root) {
    var scope = root || document;
    scope.querySelectorAll('[data-bg]').forEach(function (el) {
        el.style.backgroundImage = 'url(' + JSON.stringify(el.getAttribute('data-bg')) + ')';
    });
    scope.querySelectorAll('[data-pct-width]').forEach(function (el) {
        el.style.width = (parseFloat(el.getAttribute('data-pct-width')) || 0) + '%';
    });
    scope.querySelectorAll('[data-pct-height]').forEach(function (el) {
        el.style.height = (parseFloat(el.getAttribute('data-pct-height')) || 0) + '%';
    });
}
window.mcApplyInlineStyles = mcApplyInlineStyles;
document.addEventListener('DOMContentLoaded', function () { mcApplyInlineStyles(document); });

/* ── Lucide icons ─────────────────────────────────────────────────
 * Replace <i data-lucide="..."> placeholders with inline SVGs.
 * Called on load and after every SPA content swap. */
function renderLucideIcons() {
    if (window.lucide && lucide.createIcons) {
        lucide.createIcons();
    }
}
document.addEventListener('DOMContentLoaded', function() { renderLucideIcons(); });

/* ── Tile image picker (URL / pick a card / upload) ──────────────
 * Used by both collection groups and decks. */
function initTileImagePicker(prefix) {
    const urlInput = document.getElementById(prefix + 'ImageUrl');
    const fileInput = document.getElementById(prefix + 'ImageFile');
    const cardGrid = document.getElementById(prefix + 'CardResults');
    const searchInput = document.getElementById(prefix + 'CardSearch');
    const preview = document.getElementById(prefix + 'ImagePreview');
    const previewWrap = document.getElementById(prefix + 'ImagePreviewWrap');
    if (!urlInput || !fileInput || !cardGrid || !searchInput) return;

    function showPreview(src) {
        if (!src) { previewWrap.hidden = true; preview.src = ''; return; }
        preview.src = src;
        previewWrap.hidden = false;
    }

    urlInput.addEventListener('input', () => showPreview(urlInput.value.trim()));

    fileInput.addEventListener('change', () => {
        if (!fileInput.files.length) return;
        urlInput.value = '';
        const reader = new FileReader();
        reader.onload = e => showPreview(e.target.result);
        reader.readAsDataURL(fileInput.files[0]);
    });

    cardGrid.addEventListener('click', (e) => {
        const thumb = e.target.closest('[data-url]');
        if (!thumb) return;
        fileInput.value = '';
        urlInput.value = thumb.dataset.url;
        showPreview(thumb.dataset.url);
    });

    let timer = null;
    searchInput.addEventListener('input', () => {
        clearTimeout(timer);
        const q = searchInput.value.trim();
        if (q.length < 2) {
            cardGrid.innerHTML = '<p class="text-muted small mb-0">Type at least 2 letters of a card name.</p>';
            return;
        }
        timer = setTimeout(() => {
            fetch('/api/card_search?scope=all&q=' + encodeURIComponent(q))
                .then(r => r.json())
                .then(data => {
                    if (searchInput.value.trim() !== q) return;  // a newer search superseded this one
                    const hits = (data.results || []).filter(c => c.art_crop);
                    if (!hits.length) {
                        cardGrid.innerHTML = '<p class="text-muted small mb-0">No matching cards with art.</p>';
                        return;
                    }
                    cardGrid.replaceChildren(...hits.map(c => {
                        const img = document.createElement('img');
                        img.src = c.image || c.art_crop;
                        img.alt = c.name;
                        img.title = c.name;
                        img.dataset.url = c.art_crop;
                        img.className = 'border rounded';
                        return img;
                    }));
                })
                .catch(err => {
                    cardGrid.innerHTML = '';
                    const p = document.createElement('p');
                    p.className = 'text-danger small mb-0';
                    p.textContent = 'Could not search cards: ' + err.message;
                    cardGrid.appendChild(p);
                });
        }, 250);
    });

    showPreview(urlInput.value.trim());
}

/* ── Quick find (⌘K / sidebar field) ─────────────────────────────
 * Autocomplete card names from /api/card_names; Enter jumps to the
 * card detail page for the exact name (via /api/card_by_name). */
function initQuickFind() {
    const input = document.getElementById('quickFind');
    if (!input) return;
    const list = document.getElementById('quickFindList');
    let timer = null;

    input.addEventListener('input', function() {
        clearTimeout(timer);
        const q = input.value.trim();
        if (q.length < 2) { if (list) list.innerHTML = ''; return; }
        timer = setTimeout(async function() {
            try {
                const r = await fetch('/api/card_names?q=' + encodeURIComponent(q));
                const data = await r.json();
                if (list) list.innerHTML = (data.names || []).map(function(n) {
                    return '<option value="' + esc(n) + '">';
                }).join('');
            } catch (e) { /* ignore */ }
        }, 150);
    });

    function go(name) {
        if (!name) return;
        fetch('/api/card_by_name?name=' + encodeURIComponent(name))
            .then(function(r) { return r.ok ? r.json() : null; })
            .then(function(card) {
                if (card && card.id) window.location.href = '/card/' + card.id;
            });
    }

    input.addEventListener('keydown', function(e) {
        if (e.key === 'Enter') { e.preventDefault(); go(input.value.trim()); }
    });
}

// ⌘K / Ctrl+K focuses the quick-find field from anywhere.
document.addEventListener('keydown', function(e) {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        const input = document.getElementById('quickFind');
        if (input) { input.focus(); input.select(); }
    }
});

document.addEventListener('DOMContentLoaded', initQuickFind);

/* ── Card hover popup (desktop only) ────────────────────────────*
 * Design-faithful preview: a 290px panel beside the hovered card *
 * with the card image plus basic details (name, type line, set,  *
 * rarity, number, price). Elements opt in with data-preview-src  *
 * and optional data-preview-* attributes.                        *
 * ─────────────────────────────────────────────────────────────── */
(function() {
    if (!window.matchMedia || !window.matchMedia('(pointer: fine)').matches) return;
    var pop = document.createElement('div');
    pop.className = 'mc-hover-pop';
    pop.innerHTML =
        '<img data-k="img" alt="">' +
        '<div class="mc-hover-pop-head">' +
            '<span class="mc-hover-pop-name" data-k="name"></span>' +
            '<span class="mc-hover-pop-type" data-k="type"></span>' +
        '</div>' +
        '<div class="mc-hover-pop-meta">' +
            '<div class="mc-hp-row" data-k="setRow"><span>Set</span><span data-k="set"></span></div>' +
            '<div class="mc-hp-row" data-k="rarRow"><span>Rarity</span><span data-k="rar"></span></div>' +
            '<div class="mc-hp-row" data-k="numRow"><span>Number</span><span data-k="num"></span></div>' +
            '<div class="mc-hp-row" data-k="priceRow"><span>Price</span><span data-k="price"></span></div>' +
        '</div>';
    document.body.appendChild(pop);

    var W = 290, M = 14;
    var img = pop.querySelector('[data-k="img"]');

    function hoverCard(e) {
        return e.target.closest ? e.target.closest('[data-preview-src]') : null;
    }
    function setDetail(key, value, rowKey) {
        pop.querySelector('[data-k="' + key + '"]').textContent = value;
        if (rowKey) {
            pop.querySelector('[data-k="' + rowKey + '"]').setAttribute('data-empty', value ? 'false' : 'true');
        }
    }

    document.addEventListener('mouseover', function(e) {
        var t = hoverCard(e);
        if (!t || !t.getAttribute('data-preview-src')) return;
        // Selection mode turns tile clicks into selection toggles, so
        // the preview popup would only get in the way.
        if (t.closest('.mc-selection-on')) {
            pop.style.display = 'none';
            return;
        }
        // Mouseover also fires when moving between children of the
        // same card; only (re)fill when actually arriving at a card.
        if (e.relatedTarget && hoverCard({ target: e.relatedTarget }) === t) return;

        img.src = t.getAttribute('data-preview-src');
        setDetail('name', t.getAttribute('data-preview-name') || '');
        var type = t.getAttribute('data-preview-type') || '';
        var typeEl = pop.querySelector('[data-k="type"]');
        typeEl.textContent = type;
        typeEl.style.display = type ? '' : 'none';
        setDetail('set', t.getAttribute('data-preview-set') || '', 'setRow');
        setDetail('rar', t.getAttribute('data-preview-rar') || '', 'rarRow');
        setDetail('num', t.getAttribute('data-preview-num') || '', 'numRow');
        setDetail('price', t.getAttribute('data-preview-price') || '', 'priceRow');

        // Anchor to the right of the card, flipping to the left at
        // the viewport edge; vertically centered on the card.
        var r = t.getBoundingClientRect();
        var x = r.right + M;
        if (x + W > window.innerWidth - M) x = r.left - W - M;

        pop.style.visibility = 'hidden';
        pop.style.display = 'flex';
        var h = pop.offsetHeight;
        var y = r.top + (r.height / 2) - (h / 2);
        if (y < M) y = M;
        if (y + h > window.innerHeight - M) y = Math.max(M, window.innerHeight - h - M);
        pop.style.left = x + 'px';
        pop.style.top = y + 'px';
        pop.style.visibility = 'visible';
    });

    document.addEventListener('mouseout', function(e) {
        var t = hoverCard(e);
        if (!t) return;
        // Hide only when leaving the card for anything outside it.
        var rel = e.relatedTarget ? hoverCard({ target: e.relatedTarget }) : null;
        if (t !== rel) pop.style.display = 'none';
    });

    // Dismiss as soon as a card link is clicked: SPA navigation swaps
    // the content under the cursor without a mouseout, so the popup
    // would otherwise stay stuck over the card detail page.
    document.addEventListener('click', function(e) {
        var t = hoverCard(e);
        if (t && e.target.closest && e.target.closest('a[href]')) {
            pop.style.display = 'none';
        }
    });
})();

/* Installable app (ticket 27): register the service worker. It caches only
 * static files and the offline page (see /sw.js). Browsers allow it on HTTPS
 * and on localhost only. */
(function () {
    if (!('serviceWorker' in navigator) || !window.isSecureContext) return;
    window.addEventListener('load', function () {
        navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function () {});
    });
})();
