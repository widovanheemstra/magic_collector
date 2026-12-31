# 08: Cut over to the Svelte deck builder and remove the old one

**What to build:** `/deck/<id>` and `/deck/new` open the Svelte builder. The temporary route is gone, and so are the old deck builder page script and the template parts it used. The rest of the app stays server-rendered Jinja with plain JavaScript.

- First check the full checklist from ticket 02 in a browser against the new builder. Remove the old code only after that.
- Update `docs/dev/frontend.md`, `docs/dev/architecture.md` and `AGENTS.md`. They now say "no build step, no framework": describe the one exception and how to build it.
- Write the final report: what was checked in a browser, what was not checked, and any bugs found along the way.

Spec: `../spec.md` (Part 2, step 3, and Done when).

**Blocked by:** 05 (Editing the deck list), 06 (Card search panels), 07 (Warnings and deck actions)

**Status:** ready-for-agent

- [ ] Every checklist item passes in a browser on `/deck/<id>` and `/deck/new`
- [ ] The old deck builder script and the unused template parts are removed; the temporary route is removed
- [ ] The docs and AGENTS.md describe the Svelte builder and its build
- [ ] `uv run pytest --cov`, ruff, mypy and the type check pass
- [ ] The report says what was not verified
