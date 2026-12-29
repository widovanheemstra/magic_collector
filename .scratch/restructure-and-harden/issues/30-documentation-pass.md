# 30: Final documentation pass and changelog

**What to build:** Check every user and developer document against the finished code and write upgrade notes.

**Blocked by:** 01–29, 32 (except 31)

**Status:** ready-for-agent

**Requirements:** D1; Spec §Docs

## Acceptance criteria

- [ ] Every document listed in the spec §Docs exists and matches the code (commands, settings, routes, layers)
- [ ] `CHANGELOG.md` has upgrade notes: uv commands, `magic-collector db upgrade` (stamping existing DBs), login/single-user mode, CSRF, SVG uploads removed, upload folder moved, Elasticsearch removed, gallery replaced
- [ ] README quick start works on a clean clone (checked by hand and recorded)
- [ ] AGENTS.md is short and current; no stale facts
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments
