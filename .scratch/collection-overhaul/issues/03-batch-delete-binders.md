# 03: Select and delete binders in batch

**What to build:** A "Select" button in the Binders section header turns on select mode: clicking a tile selects it instead of opening it, and an action bar offers "Delete N binders". A confirmation modal says the cards stay in My Collection. One POST deletes all selected binders in one `unit_of_work()`; My Collection, missing ids and other users' ids are skipped silently. Select mode also covers binders hidden beyond the first 10 ("View all").

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] Select mode toggles on/off; tiles show a selected state
- [ ] Confirmation modal with the count
- [ ] New POST route deletes the listed binders; CSRF and login guard apply
- [ ] My Collection, missing and foreign ids are skipped (ownership test)
- [ ] Pool quantities are unchanged after delete
- [ ] Page JS in `static/js/pages/collection.js`, no inline JS

## Comments
