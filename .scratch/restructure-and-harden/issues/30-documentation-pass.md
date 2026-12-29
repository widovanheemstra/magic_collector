# 30: Final documentation pass and changelog

**What to build:** Check every user and developer document against the finished code and write upgrade notes.

**Blocked by:** 01–29, 32 (except 31)

**Status:** done

**Requirements:** D1; Spec §Docs

## Acceptance criteria

- [x] Every document listed in the spec §Docs exists and matches the code (commands, settings, routes, layers)
- [x] `CHANGELOG.md` has upgrade notes: uv commands, `magic-collector db upgrade` (stamping existing DBs), login/single-user mode, CSRF, SVG uploads removed, upload folder moved, Elasticsearch removed, gallery replaced
- [x] README quick start works on a clean clone (checked by hand and recorded)
- [x] AGENTS.md is short and current; no stale facts
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

Done (agent). Every doc in proposal §4a exists; the stubs are filled in (troubleshooting, hosting, features, validation, dependencies, testing), and stale facts are fixed (adding-a-feature owner note, schema/preferences/selection docstrings; AGENTS.md: removed get_card_price, price_freshness.py and set_tile_image, which no longer exist, added the price sort, shortened the testing section to rules plus a link to docs/dev/testing.md). README rewritten short: features, quick start with a login choice, doc links, Scryfall, Legal (disclaimer kept); its stale routes /get_sets and /get_set_info are gone. Added: installation (requirements, the local user, backup and restore, the 0005 owner note), running-locally (login modes, CLI table), architecture (request lifecycle, all surfaces). CHANGELOG.md has upgrade notes (uv, db upgrade/stamping, login and single-user mode, CSRF/POST, SVG uploads removed, upload folder moved, Elasticsearch removed, gallery replaced, new settings). Quick start checked on a clean clone (git clone; uv sync; cp .env.example .env; db upgrade -> 0005_owner_id; create-user; pages answer 200 through the test client). 'serve' was not started: the sandbox blocks port binding. Local Markdown links checked; external links are left to the CI lychee job.
