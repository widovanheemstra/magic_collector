// @ts-check
/* Pure helpers for the advanced-search filter widget (search.html).
 *
 * Exposed on `window` in the browser and on `globalThis` in Node so the
 * regression tests (tests/js/search_filters.test.mjs) can exercise the
 * type-to-filter set picker and the selected-set tag model without a DOM.
 */
(function (root) {
    'use strict';

    /** @param {string | null | undefined} optionText @param {string | null | undefined} query @returns {boolean} */
    function mcSetOptionMatches(optionText, query) {
        var wanted = String(query || '').toLowerCase().trim();
        if (!wanted) return true;
        return String(optionText || '').toLowerCase().indexOf(wanted) !== -1;
    }

    /* Selected-set tags: names shortened to ~12 chars with "..", at most four
     * tags shown, with an overflow flag when more sets are selected. */
    /** @param {ReadonlyArray<string | null | undefined> | null | undefined} names @returns {McSetTagModel} */
    function mcSetTagModel(names) {
        var list = (names || []).map(function (name) {
            var full = String(name || '');
            return {
                name: full,
                label: full.length <= 12 ? full : full.slice(0, 12) + '..'
            };
        });
        return {
            tags: list.slice(0, 4),
            overflow: list.length > 4
        };
    }

    root.mcSetOptionMatches = mcSetOptionMatches;
    root.mcSetTagModel = mcSetTagModel;
})(typeof window !== 'undefined' ? window : globalThis);
