/* Pure helpers for the advanced-search filter widget (search.html).
 *
 * Exposed on `window` in the browser and on `globalThis` in Node so the
 * regression tests (tests/js/search_filters.test.mjs) can exercise the
 * type-to-filter set picker without a DOM.
 */
(function (root) {
    'use strict';

    function mcSetOptionMatches(optionText, query) {
        var wanted = String(query || '').toLowerCase().trim();
        if (!wanted) return true;
        return String(optionText || '').toLowerCase().indexOf(wanted) !== -1;
    }

    root.mcSetOptionMatches = mcSetOptionMatches;
})(typeof window !== 'undefined' ? window : globalThis);