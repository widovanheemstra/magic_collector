/* Pure helpers shared by every page script (no DOM access).
 *
 * Exposed on `window` (browser) and `globalThis` (Node tests:
 * tests/js/dom_utils.test.mjs).
 */
(function (root) {
    'use strict';

    var ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

    /* Escape text for use inside HTML text or a quoted attribute. */
    function esc(value) {
        return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) { return ESCAPES[c]; });
    }

    /* <img> pips for a mana cost like "{2}{W/U}" (Scryfall symbol SVGs), escaped. */
    function manaPipsHtml(cost) {
        if (!cost) return '';
        return (String(cost).match(/\{[^{}]+\}/g) || []).map(function (s) {
            var sym = s.replace(/[^0-9A-Za-z]/g, '');
            return '<img class="mc-mana" src="https://svgs.scryfall.io/card-symbols/' + sym +
                '.svg" alt="' + esc(s) + '" width="13" height="13">';
        }).join('');
    }

    /* Format a money amount with its symbol ("" for a zero or missing amount). */
    function formatMoney(symbol, amount) {
        var n = Number(amount);
        return n ? String(symbol || '') + n.toFixed(2) : '';
    }

    /* Parse the JSON of a <script type="application/json" id="..."> block, or {} when absent. */
    function pageData(id, doc) {
        var d = doc || root.document;
        var el = d && d.getElementById(id);
        if (!el) return {};
        try { return JSON.parse(el.textContent || '{}'); } catch (e) { return {}; }
    }

    root.esc = esc;
    root.mcManaPipsHtml = manaPipsHtml;
    root.mcFormatMoney = formatMoney;
    root.mcPageData = pageData;
})(typeof window !== 'undefined' ? window : globalThis);
