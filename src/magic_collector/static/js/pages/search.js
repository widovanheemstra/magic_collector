// @ts-check
/* Search page: bind the advanced-search form and focus the first field. */
(function () {
    if (window.mcAdvancedSearch) window.mcAdvancedSearch.initAll();
    /* Keep the first structured field focused for fast entry. */
    var searchInput = /** @type {HTMLInputElement | null} */ (document.querySelector('.mc-search-fields input'));
    if (searchInput) searchInput.focus();
})();
