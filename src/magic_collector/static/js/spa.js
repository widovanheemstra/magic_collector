// @ts-check
/* SPA router: swaps #spaContent on same-origin link clicks (loaded once by base.html).
 *
 * Page scripts inside #spaContent are <script src> tags; runScripts()
 * recreates them after a swap so they run again for the new content.
 */
/* ── SPA Router ─────────────────────────────────────────────────── *
 *  Intercepts same-origin link clicks and swaps #spaContent only,  *
 *  keeping the navbar (and its loaded theme) alive across pages.   *
 * ────────────────────────────────────────────────────────────────── */
(function() {
    /** @type {Element[]} */
    var pageAssets = []; // <link>/<style> hoisted from current page into <head>

    function cleanPageAssets() {
        pageAssets.forEach(function(el) { if (el.parentNode) el.parentNode.removeChild(el); });
        pageAssets = [];
    }

    // Scripts injected via innerHTML do not execute; recreate them.
    /** @param {ParentNode} container */
    function runScripts(container) {
        container.querySelectorAll('script').forEach(function(old) {
            var s = document.createElement('script');
            // Inserted scripts are async by default; keep page scripts in order.
            s.async = false;
            Array.from(old.attributes).forEach(function(a) { s.setAttribute(a.name, a.value); });
            s.textContent = old.textContent;
            /** @type {ParentNode & Node} */ (old.parentNode).replaceChild(s, old);
        });
    }

    /* Mirror the server-side nav highlighting (NAV_ACTIVE_BY_ENDPOINT)
     * after client-side navigations, which only swap the main content.
     * Elements opt in with data-spa-exact (pipe-separated exact paths),
     * data-spa-prefix (pipe-separated prefixes). */
    /** @param {string} pathname */
    function syncSidebar(pathname) {
        document.querySelectorAll('[data-spa-exact], [data-spa-prefix]').forEach(function(el) {
            var on = false;
            var exact = el.getAttribute('data-spa-exact');
            if (exact) {
                on = exact.split('|').some(function(p) { return pathname === p; });
            }
            if (!on) {
                var prefix = el.getAttribute('data-spa-prefix');
                if (prefix) {
                    on = prefix.split('|').some(function(p) { return pathname.indexOf(p) === 0; });
                }
            }
            el.classList.toggle('is-active', on);
        });
    }
    window.syncSidebar = syncSidebar;

    /** @param {string} url @param {boolean} [push] push a history entry (default true) */
    function navigate(url, push) {
        if (push === undefined) push = true;
        window.mcNavigationGuard = null;
        document.querySelectorAll('.modal.show').forEach(function(el) {
            var found = bootstrap.Modal.getInstance(el);
            if (!found) return;
            var m = found;
            m.hide();
            // Bootstrap ignores hide() while a dialog is still opening (its fade-in): close
            // it once it is open, or its backdrop stays over the next page. A dialog that
            // did close never fires this, and its element leaves with the page.
            el.addEventListener('shown.bs.modal', function() { m.hide(); }, { once: true });
        });

        fetch(url)
            .then(function(r) {
                if (!r.ok) throw new Error(String(r.status));
                var finalUrl = new URL(r.url).pathname + new URL(r.url).search;
                return r.text().then(function(html) { return { html: html, url: finalUrl }; });
            })
            .then(function(res) {
                var doc = new DOMParser().parseFromString(res.html, 'text/html');
                var newEl = doc.getElementById('spaContent');
                var container = document.getElementById('spaContent');
                if (!newEl || !container) { window.location.href = url; return; }

                if (push) history.pushState({ url: res.url }, '', res.url);
                var t = doc.querySelector('title');
                if (t) document.title = t.textContent;

                // The current page is left: components mounted in it (the Svelte
                // deck builder, ADR 0009) unmount and drop their listeners.
                document.dispatchEvent(new Event('mc:page-leave'));
                cleanPageAssets();

                // Hoist page-specific <link>/<style> to <head> before replacement
                newEl.querySelectorAll('link[rel="stylesheet"], style').forEach(function(el) {
                    document.head.appendChild(el);
                    pageAssets.push(el);
                });

                // Safe: content is always fetched from same-origin only
                // (enforced by the origin check in the click handler below)
                container.innerHTML = newEl.innerHTML; // nosec
                runScripts(container);
                window.mcApplyInlineStyles(container);
                renderLucideIcons();
                syncSidebar(res.url.split('?')[0]);
                window.scrollTo(0, 0);
            })
            .catch(function() { window.location.href = url; });
    }

    /* Leave-page guard: deck builder pages register a guard when they
     * have unsaved work. Intercept navigation and offer Save / Cancel /
     * Neglect before proceeding. */
    /** @type {(() => void) | null} */
    var guardAction = null;
    var leaveModal = document.createElement('div');
    leaveModal.className = 'mc-leave-modal';
    leaveModal.hidden = true;
    leaveModal.innerHTML =
        '<div class="mc-leave-box" role="dialog" aria-modal="true" aria-labelledby="mcLeaveMsg">' +
            '<p id="mcLeaveMsg" data-k="msg"></p>' +
            '<div class="mc-leave-actions">' +
                '<button type="button" class="mc-btn mc-btn-primary" data-k="save">Save deck</button>' +
                '<button type="button" class="mc-btn mc-btn-secondary" data-k="cancel">Cancel</button>' +
                '<button type="button" class="mc-btn mc-btn-danger" data-k="discard">Drop</button>' +
            '</div>' +
        '</div>';
    document.body.appendChild(leaveModal);

    /** @param {() => void} action */
    function runGuarded(action) {
        var guard = window.mcNavigationGuard;
        if (!guard || !guard.isDirty()) { action(); return; }
        guardAction = action;
        /** @type {Element} */ (leaveModal.querySelector('[data-k="msg"]')).textContent =
            guard.message ? guard.message() : 'Save your changes before leaving?';
        leaveModal.hidden = false;
    }

    leaveModal.addEventListener('click', function(e) {
        const btn = /** @type {HTMLButtonElement | null} */ (/** @type {Element} */ (e.target).closest('button[data-k]'));
        if (!btn) return;
        var act = btn.getAttribute('data-k');
        var guard = window.mcNavigationGuard;
        if (act === 'cancel') {
            leaveModal.hidden = true;
            guardAction = null;
            return;
        }
        if (act === 'discard') {
            leaveModal.hidden = true;
            if (guard && guard.discard) guard.discard();
            var proceed = guardAction;
            guardAction = null;
            if (proceed) proceed();
            return;
        }
        if (act === 'save') {
            if (!guard || !guard.save) { leaveModal.hidden = true; return; }
            btn.disabled = true;
            Promise.resolve(guard.save()).then(function(ok) {
                btn.disabled = false;
                if (!ok) return;
                leaveModal.hidden = true;
                var proceed = guardAction;
                guardAction = null;
                if (proceed) proceed();
            }).catch(function() { btn.disabled = false; });
        }
    });

    window.spaNavigate = function(url, push) {
        runGuarded(function() { navigate(url, push); });
    };
    syncSidebar(window.location.pathname);

    window.addEventListener('beforeunload', function(e) {
        var guard = window.mcNavigationGuard;
        if (guard && guard.isDirty()) {
            e.preventDefault();
            e.returnValue = '';
        }
    });

    document.addEventListener('click', function(e) {
        var a = /** @type {HTMLAnchorElement | null} */ (/** @type {Element} */ (e.target).closest('a[href]'));
        if (!a) return;
        if (a.hasAttribute('data-bs-toggle') || a.hasAttribute('data-bs-dismiss')) return;
        if (a.hasAttribute('download') || a.target === '_blank' || a.hasAttribute('data-no-spa')) return;
        var href = a.getAttribute('href');
        if (!href || href.charAt(0) === '#') return;
        try {
            // Query-only hrefs resolve against the current page's
            // path (see static/js/spa-href.js); null = cross-origin,
            // let the browser handle it.
            const resolved = window.spaResolveHref(href, window.location);
            if (resolved === null) return;
            e.preventDefault();
            runGuarded(function() { navigate(resolved); });
        } catch(err) { /* invalid URL, let browser handle */ }
    });

    window.addEventListener('popstate', function() {
        navigate(window.location.pathname + window.location.search + window.location.hash, false);
    });
})();
