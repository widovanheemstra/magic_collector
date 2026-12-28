# 29: Per-user collections, binders, decks and settings

**What to build:** Each user has their own collection, binders, decks and settings (decision D9). The Scryfall mirror stays shared.

**Blocked by:** 28

**Status:** ready-for-agent

**Requirements:** D9, D21; ADR 0007; C11

## Acceptance criteria

- [ ] Alembic revision adds `owner_id` (FK users, not null) to `user_collection`, `collection_groups`, `decks`, and user settings; memberships and `deck_cards` are owned through their parent
- [ ] Migration assigns all existing rows to the first user (created if none exists) and keeps My Collection; each new user gets their own My Collection
- [ ] Repositories now use the `owner` argument in every query on owned data; no unscoped get-by-id remains
- [ ] A parameterised test over all owned routes checks that user A cannot read, change or delete user B's data (404, not 403, so ids don't leak)
- [ ] ADR 0001 rules still hold per user; collection value and totals are per user
- [ ] Anonymous users can still use card/set/search pages; owned-only search filters require login
- [ ] GLOSSARY.md gains *user* and *owner*
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Out of scope

Sharing (Q7, not defined yet).

## Comments

