// @ts-check
/* Magic Collector service worker (ticket 27).
 *
 * Caches only the app shell: static files under /static/ and the offline page.
 * It never caches pages (they hold personal data), API answers, uploads or any
 * request that is not a GET. When the network is down, a page request gets the
 * offline page instead.
 *
 * Served by the app at /sw.js, so its scope is the whole site; the app puts its
 * version into CACHE, so a new release drops the old cache.
 */
'use strict';

/* lib.webworker types `self` as a plain worker; this file runs as a service worker. */
var sw = /** @type {ServiceWorkerGlobalScope} */ (/** @type {unknown} */ (self));

var CACHE = 'mc-shell-__VERSION__';
var OFFLINE_URL = '/offline';
var SHELL = [
    OFFLINE_URL,
    '/static/css/app.css',
    '/static/vendor/bootstrap-5.1.3/bootstrap.min.css',
    '/static/vendor/fonts/barlow.css',
    '/static/android-chrome-192x192.png',
    '/static/favicon-32x32.png'
];

sw.addEventListener('install', function (event) {
    event.waitUntil(
        caches.open(CACHE).then(function (cache) { return cache.addAll(SHELL); })
            .then(function () { return sw.skipWaiting(); })
    );
});

sw.addEventListener('activate', function (event) {
    event.waitUntil(
        caches.keys().then(function (keys) {
            return Promise.all(keys.filter(function (key) {
                return key.indexOf('mc-shell-') === 0 && key !== CACHE;
            }).map(function (key) { return caches.delete(key); }));
        }).then(function () { return sw.clients.claim(); })
    );
});

/** @param {Cache} cache @param {URL} url */
function dropOtherVersions(cache, url) {
    return cache.keys().then(function (keys) {
        return Promise.all(keys.filter(function (key) {
            var other = new URL(key.url);
            return other.pathname === url.pathname && other.search !== url.search;
        }).map(function (key) { return cache.delete(key); }));
    });
}

/** @param {URL} url */
function isStatic(url) {
    return url.origin === self.location.origin && url.pathname.indexOf('/static/') === 0;
}

sw.addEventListener('fetch', function (event) {
    var request = event.request;
    if (request.method !== 'GET') return;            // writes always go to the network
    var url = new URL(request.url);
    if (url.origin !== self.location.origin) return; // Scryfall images: the browser's own cache

    if (request.mode === 'navigate') {
        // Pages are never stored; offline, show the offline page.
        // The offline page is part of the shell, cached on install.
        event.respondWith(fetch(request).catch(function () {
            return /** @type {Promise<Response>} */ (caches.match(OFFLINE_URL));
        }));
        return;
    }
    if (!isStatic(url)) return;                      // /api/, /uploads/ ...: network only

    // Static files: answer from the cache, refresh it in the background.
    // Pages link static files with ?v=<version>, so a changed file has a new
    // URL and is fetched; its older versions are dropped from the cache.
    // Offline, any cached version of the file will do.
    event.respondWith(caches.open(CACHE).then(function (cache) {
        return cache.match(request).then(function (cached) {
            var network = fetch(request).then(function (response) {
                if (response.ok) {
                    cache.put(request, response.clone());
                    dropOtherVersions(cache, url);
                }
                return response;
            });
            if (cached) {
                event.waitUntil(network.catch(function () {}));
                return cached;
            }
            // Offline and never cached: no answer, the request fails as it would without the worker.
            return network.catch(function () {
                return /** @type {Promise<Response>} */ (cache.match(request, { ignoreSearch: true }));
            });
        });
    }));
});
