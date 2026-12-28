# 25: Move inline JavaScript from templates into static modules

**What to build:** About 1,950 lines of inline `<script>` live in templates. Move them to `static/js/<page>.js` so they can be linted, tested and covered by a strict CSP.

**Blocked by:** 22

**Status:** ready-for-agent

**Requirements:** S10; Spec §Frontend

## Acceptance criteria

- [ ] No inline `<script>` blocks and no inline event handlers (`onclick=` etc.) remain in templates; data the scripts need is passed via `data-*` attributes or a JSON `<script type="application/json">` block
- [ ] One module per page plus shared helpers (`esc`, CSRF fetch, mana pips); pure helpers exposed for Node tests like the existing ones
- [ ] Prefer `textContent`/DOM building over `innerHTML`; remaining `innerHTML` uses go through `esc()` and are listed in the ticket comments
- [ ] Node tests for the extracted pure helpers; behaviour checked in the browser for each page (list them in the comments)
- [ ] `docs/dev/frontend.md` written
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Notes

May be split per page into several PRs; keep the ticket open until all pages are done.

## Comments

