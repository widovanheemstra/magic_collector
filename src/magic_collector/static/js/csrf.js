// @ts-check
/* CSRF token for every state-changing fetch (ticket 22).
 *
 * The server renders the session's token into <meta name="csrf-token">.
 * This file wraps window.fetch once: a same-origin request with a method
 * other than GET/HEAD/OPTIONS gets an X-CSRFToken header, so page scripts
 * keep calling fetch() as before. Cross-origin requests never get the token.
 *
 * Pure helpers are exposed on `window` (browser) and `globalThis` (Node) for
 * tests/js/csrf.test.mjs.
 */
(function (root) {
    'use strict';

    var SAFE_METHODS = ['GET', 'HEAD', 'OPTIONS', 'TRACE'];

    /* True when a request to `url` with `method` must carry the token. */
    /** @param {string | null | undefined} method @param {string} url @param {string} origin @returns {boolean} */
    function csrfNeedsToken(method, url, origin) {
        var m = (method || 'GET').toUpperCase();
        if (SAFE_METHODS.indexOf(m) !== -1) return false;
        try {
            return new URL(url, origin).origin === origin;
        } catch (e) {
            return false;
        }
    }

    /* The init object for fetch with the token header added (input left unchanged). */
    /** @param {RequestInit | null | undefined} init @param {string | null} token @returns {RequestInit} */
    function csrfWithToken(init, token) {
        var out = Object.assign({}, init || {});
        var headers = new Headers(out.headers || {});
        if (!headers.has('X-CSRFToken')) headers.set('X-CSRFToken', String(token));  // String(): Headers.set coerces a null the same way
        out.headers = headers;
        return out;
    }

    /** @returns {string | null} null when the meta tag has no content attribute */
    function csrfToken() {
        var meta = root.document && root.document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute('content') : '';
    }

    root.csrfNeedsToken = csrfNeedsToken;
    root.csrfWithToken = csrfWithToken;
    root.csrfToken = csrfToken;

    if (root.fetch && root.document && !(/** @type {McCsrfFetch} */ (root.fetch)).mcCsrf) {
        var nativeFetch = root.fetch.bind(root);
        /** @type {McCsrfFetch} */
        var wrapped = function (input, init) {
            var url = typeof input === 'string' ? input : (input && typeof input === 'object' && 'url' in input && input.url) || String(input);
            var method = (init && init.method) || (input && typeof input === 'object' && 'method' in input && input.method) || 'GET';
            if (csrfNeedsToken(method, url, root.location.origin)) {
                init = csrfWithToken(init, csrfToken());
            }
            return nativeFetch(input, init);
        };
        wrapped.mcCsrf = true;
        root.fetch = wrapped;
    }
})(typeof window !== 'undefined' ? window : globalThis);
