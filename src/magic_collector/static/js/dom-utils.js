// @ts-check
/* Pure helpers shared by every page script (no DOM access).
 *
 * Exposed on `window` (browser) and `globalThis` (Node tests:
 * tests/js/dom_utils.test.mjs).
 */
(function (root) {
    'use strict';

    /** @type {Record<string, string>} */
    var ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

    /* Escape text for use inside HTML text or a quoted attribute. */
    /** @param {unknown} value @returns {string} */
    function esc(value) {
        return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) { return ESCAPES[c]; });
    }

    /* <img> pips for a mana cost like "{2}{W/U}" (Scryfall symbol SVGs), escaped. */
    /** @param {string | null | undefined} cost @returns {string} */
    function manaPipsHtml(cost) {
        if (!cost) return '';
        return (String(cost).match(/\{[^{}]+\}/g) || []).map(function (s) {
            var sym = s.replace(/[^0-9A-Za-z]/g, '');
            return '<img class="mc-mana" src="https://svgs.scryfall.io/card-symbols/' + sym +
                '.svg" alt="' + esc(s) + '" width="13" height="13">';
        }).join('');
    }

    /* Format a money amount with its symbol ("" for a zero or missing amount). */
    /** @param {string | null | undefined} symbol @param {unknown} amount @returns {string} */
    function formatMoney(symbol, amount) {
        var n = Number(amount);
        return n ? String(symbol || '') + n.toFixed(2) : '';
    }

    /* Parse the JSON of a <script type="application/json" id="..."> block, or {} when absent. */
    /** @param {string} id @param {Document} [doc] @returns {unknown} */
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
