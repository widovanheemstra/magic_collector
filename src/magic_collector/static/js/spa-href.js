// @ts-check
/* Pure href resolution for the SPA click router (base.html).
 *
 * Query-only hrefs (?owned=1) must reload the *current* page with its
 * parameters. Resolving them against the origin — as a bare base does —
 * drops the path and lands on Home, which is the bug class fixed here:
 * query-only hrefs resolve against the current page's path instead.
 * Every other href keeps resolving against the origin exactly as before.
 *
 * Exposed on `window` in the browser and on `globalThis` in Node so the
 * regression tests (tests/js/spa_href.test.mjs) can exercise the class
 * without a DOM.
 */
(function (root) {
    'use strict';

    /** @param {string} href @param {McLocationLike} location @returns {string | null} */
    function spaResolveHref(href, location) {
        var base = href.charAt(0) === '?' ? location.origin + location.pathname : location.origin;
        var url = new URL(href, base);
        // Cross-origin (or non-http scheme): let the browser handle it.
        if (url.origin !== location.origin) return null;
        return url.pathname + url.search + url.hash;
    }

    root.spaResolveHref = spaResolveHref;
})(typeof window !== 'undefined' ? window : globalThis);
