# 29: Per-user collections, binders, decks and settings

**What to build:** Each user has their own collection, binders, decks and settings (decision D9). The Scryfall mirror stays shared.

**Blocked by:** 28

**Status:** done

**Requirements:** D9, D21; ADR 0007; C11

## Acceptance criteria

- [x] Alembic revision adds `owner_id` (FK users, not null) to `user_collection`, `collection_groups`, `decks`, and user settings; memberships and `deck_cards` are owned through their parent
- [x] Migration assigns all existing rows to the first user (created if none exists) and keeps My Collection; each new user gets their own My Collection
- [x] Repositories now use the `owner` argument in every query on owned data; no unscoped get-by-id remains
- [x] A parameterised test over all owned routes checks that user A cannot read, change or delete user B's data (404, not 403, so ids don't leak)
- [x] ADR 0001 rules still hold per user; collection value and totals are per user
- [x] Anonymous users can still use card/set/search pages; owned-only search filters require login
- [x] GLOSSARY.md gains *user* and *owner*
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Out of scope

Sharing (Q7, not defined yet).

## Comments

Done (agent). Revision 0005_owner_id: owner_id (FK users, NOT NULL) on user_collection, collection_groups, decks, settings; existing rows go to the first user (a passwordless admin 'local' user is created when none exists); per-owner uniqueness (owner, card, finish), (owner, set), settings PK (owner_id, key); binder_cards/deck_cards owned through their parent; no downgrade. repositories/ownership.py filters (pool_of/groups_of/decks_of; owner=None = anonymous, owns nothing); every owned query scoped, writes need owner:int; another user's row answers 404 (binders, decks, selection targets, bulk add, uploads). New accounts get their own My Collection. Public currency switch is cookie-only for anonymous visitors. tests/web/test_ownership.py: 20 parameterised cross-user attacks (404 + data unchanged), per-user pages/totals/settings/clear/delete-all, uploads served only to the owner. Behaviour changes for the owner to note: deleting a missing deck is now 404 (was a silent no-op); /collection/<id> for a missing binder is 404 (was a redirect). In accounts mode the pre-accounts data belongs to 'local': run set-password local to reach it.

Follow-up (2026-12-29, owner request): the friendly answers for missing items are back. A missing binder page, make_deck or update goes back to /collection with a flash; deleting a missing deck or binder is a no-op success. Another user's id still gets exactly the answer a missing id gets; tests/web/test_ownership.py now compares the two and checks the data is unchanged. Mobile tab bar also gained Log out / Log in.
