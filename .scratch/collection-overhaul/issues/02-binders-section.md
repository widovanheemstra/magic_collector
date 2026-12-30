# 02: Binders section and page layout

**What to build:** `/collection` becomes: header (title + Update prices), stats, a "Binders" section, then the "By set" table. The Binders section has "New binder", the filter box ("Filter binders by name…", matches binder names only) and the binder tiles without My Collection. Recent limit goes from 5 to 10, wrapping onto more rows on wide screens. The "Binders & sets / All cards" toggle and `view=cards` are removed; `/collection?view=cards` redirects to `/collection/owned` once ticket 04 lands (until then to `/collection`).

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] My Collection is not shown as a binder tile
- [ ] "Binders" heading with New binder and the filter box inside the section
- [ ] Filter matches binder names only, including binders beyond the first 10
- [ ] Up to 10 recent binders, wrapping grid, "View all N binders" beyond that
- [ ] View toggle and `view=cards` removed
- [ ] Docs updated (user collection guide)

## Comments
