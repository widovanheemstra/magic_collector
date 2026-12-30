# 02: Refuse another user's upload URL on decks

**What to build:** The owner check from ticket 01 on every deck route that takes a user-supplied tile URL: `services/decks.save_form` (`/update_deck`, both header-only and with card lists) and `save_draft` (`/api/deck/save_draft`). Errors use the helpers from 01 (JSON 400 with the `image_url` field error, or the HTML flash shape the route already uses). When the check fails, nothing is written. `set_uploaded_cover` writes an app-made URL and does not check.

Write the tests first and see them fail.

Spec: `../spec.md` (Acceptance check, problem 1).

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] User B saving user A's upload URL on a deck via `/update_deck` (header-only and full) and `/api/deck/save_draft` gets the field error; B's deck is unchanged; `GET` of the URL as B answers 404
- [ ] A non-existent `/uploads/` URL gets exactly the same error text
- [ ] Re-saving your own deck with its current upload URL succeeds and keeps the image
- [ ] Your own binder upload used as a deck cover (and the other way around) is accepted and served
- [ ] Scryfall URLs and an empty URL behave as before
- [ ] `set_uploaded_cover` is not checked, and no user route can use that bypass
- [ ] Docs from 01 still accurate for decks
- [ ] pytest --cov, ruff, mypy (baseline and strict) pass

## Comments
