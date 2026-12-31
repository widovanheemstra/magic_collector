// @ts-check
/* Resolve a "system" theme to light/dark before first paint (loaded in <head>).
 * The stored preference is in <html data-theme-pref="...">. */
(function () {
    var root = document.documentElement;
    if (root.getAttribute('data-theme-pref') === 'system') {
        var dark = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches;
        root.setAttribute('data-theme', dark ? 'dark' : 'light');
    }
})();
