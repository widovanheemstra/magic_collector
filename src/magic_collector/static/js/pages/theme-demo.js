// @ts-check
/* Theme demo page (debug only): switch between the Kaldheim demo stylesheets. */
(function () {
    'use strict';
    /** @type {Record<string, string | undefined>} */
    const DEMO_THEME_FILES = {
        ice:  '/static/css/kaldheim-theme.css',
        dark: '/static/css/kaldheim-dark-theme.css',
    };

    /** @param {string | null} theme 'ice', 'dark' or 'none' */
    function applyTheme(theme) {
        const link = /** @type {HTMLLinkElement} */ (document.getElementById('themeStylesheet'));
        if (theme === 'none') {
            link.href = '';
            link.disabled = true;
        } else {
            link.href = DEMO_THEME_FILES[String(theme)] || '';
            link.disabled = false;
        }
        sessionStorage.setItem('demoTheme', String(theme));
    }

    // Restore the last demo-page selection (defaults to Kaldheim Ice).
    // Uses sessionStorage so it doesn't persist across page loads.
    (function() {
        const saved = sessionStorage.getItem('demoTheme') || 'ice';
        applyTheme(saved);
        window.mcActions['demo-theme'] = el => applyTheme(el.getAttribute('data-theme-name'));
})();
    window.mcActions['demo-theme'] = el => applyTheme(el.getAttribute('data-theme-name'));
})();
