// @ts-check
/* Shared behavior for the reusable advanced-search form component.
 * Handles type-to-filter set list, selected-set tags, and the
 * "My collection only" filter over the set list. */
(function (root) {
    'use strict';

    /** @param {HTMLFormElement | null} formOrNull an advanced-search <form> */
    function initForm(formOrNull) {
        if (!formOrNull || formOrNull.dataset.searchBound === '1') return;
        const form = formOrNull;
        form.dataset.searchBound = '1';

        var options = Array.from(form.querySelectorAll('[data-set-option]'));
        var filterInput = /** @type {HTMLInputElement | null} */ (form.querySelector('[data-set-filter]'));
        const setTags = form.querySelector('[data-set-tags]');
        var owned = /** @type {HTMLInputElement | null} */ (form.querySelector('input[name="owned"]'));

        function applyFilter() {
            var query = filterInput ? filterInput.value : '';
            var ownedOnly = !!(owned && owned.checked);
            options.forEach(function (option) {
                var isOwned = option.getAttribute('data-set-owned') === '1';
                if (ownedOnly && !isOwned) {
                    var box = /** @type {HTMLInputElement | null} */ (option.querySelector('input[type="checkbox"]'));
                    if (box) box.checked = false;
                }
                var text = option.getAttribute('data-set-text') || '';
                var matches = root.mcSetOptionMatches
                    ? root.mcSetOptionMatches(text, query)
                    : text.indexOf(String(query || '').toLowerCase().trim()) !== -1;
                /** @type {HTMLElement} */ (option).hidden = !((!ownedOnly || isOwned) && matches);
            });
        }

        function renderSetTags() {
            if (!setTags) return;
            var checkboxes = /** @type {HTMLInputElement[]} */ (Array.from(
                form.querySelectorAll('input[name="set"]:checked')
            ));
            var names = checkboxes.map(function (box) {
                var option = box.closest('[data-set-option]');
                return (option && option.getAttribute('data-set-name')) || box.value;
            });
            var model = root.mcSetTagModel
                ? root.mcSetTagModel(names)
                : { tags: names.map(function (n) { return { name: n, label: n }; }), overflow: false };
            setTags.innerHTML = '';
            var codes = checkboxes.map(function (box) { return box.value; });
            model.tags.forEach(function (tag, idx) {
                var span = document.createElement('span');
                span.className = 'mc-set-tag';
                span.title = tag.name;
                span.setAttribute('data-set-code', codes[idx]);
                var remove = document.createElement('button');
                remove.type = 'button';
                remove.className = 'mc-set-tag-x';
                remove.setAttribute('data-remove-set', codes[idx]);
                remove.setAttribute('aria-label', 'Remove ' + tag.name);
                remove.textContent = '×';
                span.appendChild(remove);
                span.appendChild(document.createTextNode(tag.label));
                setTags.appendChild(span);
            });
            if (model.overflow) {
                var more = document.createElement('span');
                more.className = 'mc-set-tag mc-set-tag-more';
                more.title = 'More sets selected';
                more.textContent = '..';
                setTags.appendChild(more);
            }
        }

        if (filterInput) {
            filterInput.addEventListener('keydown', function (event) {
                if (event.key === 'Enter') event.preventDefault();
            });
            filterInput.addEventListener('input', applyFilter);
        }
        options.forEach(function (option) {
            var box = option.querySelector('input[type="checkbox"]');
            if (box) box.addEventListener('change', renderSetTags);
        });
        if (setTags) {
            setTags.addEventListener('click', function (event) {
                var target = /** @type {Element} */ (event.target);
                var remove = target.closest ? target.closest('[data-remove-set]') : null;
                if (!remove) return;
                var code = remove.getAttribute('data-remove-set');
                var box = /** @type {HTMLInputElement | null} */ (form.querySelector('input[name="set"][value="' + code + '"]'));
                if (box) box.checked = false;
                renderSetTags();
            });
        }
        if (owned) {
            owned.addEventListener('change', function () {
                applyFilter();
                renderSetTags();
                if (form.getAttribute('data-auto-submit-owned') === '1') form.submit();
            });
        }
        var reset = form.querySelector('[data-search-reset]');
        if (reset) {
            reset.addEventListener('click', function () {
                form.reset();
                if (filterInput) filterInput.value = '';
                applyFilter();
                renderSetTags();
                form.dispatchEvent(new CustomEvent('mc-search-reset', { bubbles: true }));
            });
        }

        applyFilter();
        renderSetTags();
    }

    /** @param {ParentNode | null} [scope] */
    function initAll(scope) {
        var container = scope || document;
        /** @type {ArrayLike<HTMLFormElement>} */
        var forms = container.querySelectorAll ? container.querySelectorAll('[data-advanced-search]') : [];
        Array.prototype.forEach.call(forms, initForm);
    }

    root.mcAdvancedSearch = { init: initForm, initAll: initAll };
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function () { initAll(); });
    } else {
        initAll();
    }
})(window);
