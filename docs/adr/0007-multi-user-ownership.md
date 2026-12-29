# Multi-user ownership

The app is single-user today, but it must run online with accounts later. We decided that **each user owns a collection, binders, decks and settings**, that the **Scryfall mirror is shared and global**, and that **ownership is enforced in repositories**. Sharing between users is not defined and nothing is built for it. Spec decisions D9, D15 and D21: [spec](../../.scratch/restructure-and-harden/spec.md).

## Decision

- **Owned tables:** `user_collection`, binders (collection groups) with their memberships, `decks` with `deck_cards`, and user settings (currency, theme). Each gets an `owner_id` (foreign key to `users`).
- **Shared tables:** `cards`, `sets` and the history tables. They are the same for everyone.
- **Owner-scoped repositories:** a repository for owned data takes the current owner as a required argument, and every query filters on it. There is no "get by id" without an owner. A parameterised test checks that user A cannot read or change user B's data through any owned route.
- **Public pages:** card, set and search pages work without login ([ADR 0008](0008-scryfall-and-fan-content-compliance.md), C11). Personal pages and all changes need a login.
- **Per-user pool:** each user gets their own My Collection when the account is created. [ADR 0001](0001-single-pool-collection-with-binders-as-views.md) holds per user.

## How ownership is introduced

The surface tickets (16–21) move code to the new layers and give repositories an `owner` argument that is **ignored**. Ticket 29 then adds the `owner_id` columns in **one** Alembic migration that creates the first user and assigns every existing row to them. This keeps the moves small and puts the data change in one reviewable place.

## Considered Options

- **Add `owner_id` first, move code afterwards.** Rejected: it would change the schema while the old SQL is still scattered in `legacy.py`.
- **A separate database per user.** Rejected: it multiplies migrations and the Scryfall mirror would be copied per user.
- **Row filtering in routes or SQLAlchemy events.** Rejected: easy to forget in one route. A required argument makes forgetting a type error.

## Consequences

- Sharing will be a separate record (item, owner, visibility) added later; read-only share pages must not expose other data of the owner.
- Local single-user mode ([ADR 0005](0005-deployments-and-security-model.md)) uses one built-in owner.

## Status

Implemented in ticket 29 (revision `0005_owner_id`). Anonymous visitors are `owner=None` and own nothing.
