# 06: Sortable "By" table columns

**What to build:** Every column header except the icon column is a link that cycles Ascending → Descending → Clear (`?sort=<column>&dir=asc|desc`; no `sort` = default order), keeping `by=`. Headers show ▲, ▼ or ⇅. Clear returns the perspective's default order (Set: most owned first; others: domain order). Changing the perspective resets the sort. A pure sort helper in `domain/`; invalid values fall back to the default. Works without JS.

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] Header links compute the next state of the cycle
- [ ] Sort by each column in each perspective (text, date, numeric)
- [ ] Invalid `sort`/`dir` fall back to the default order
- [ ] Perspective dropdown links drop `sort`/`dir`
- [ ] Domain tests for the sort helper; web tests for the headers
- [ ] AGENTS.md "Collection sorting" note updated

## Comments
