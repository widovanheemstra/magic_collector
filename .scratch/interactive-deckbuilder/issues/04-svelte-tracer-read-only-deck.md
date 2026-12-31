# 04: Svelte tracer bullet: the read-only deck list

**What to build:** The first working path through the stack chosen in the ADR. On the new builder page (the route from the ADR), a Svelte component shows a deck's main deck and sideboard, with quantities, totals and prices, from a JSON endpoint. It works for a saved deck and for an unsaved new deck. Nothing can be edited yet. The old builder stays as it is.

- The build works as the ADR says: `uv sync` plus `magic-collector serve` still works, CI builds or checks the bundle, and the type check covers the Svelte/TS code.
- The component mounts on a full page load and on SPA navigation. It unmounts cleanly when you navigate away (check by navigating back and forth).
- The data reaches the page through a `|tojson` block or a private, owner-scoped JSON endpoint. Prices come from the server's pricing rules, with no price logic in the client.
- The CSP is not weakened. No inline JS or CSS, no CDN. Full card images are never cropped or altered, and art crops show the artist credit.

Spec: `../spec.md` (Part 2). Decisions: the ADR from ticket 03.

**Blocked by:** 01 (Type-check every app script with tsc), 02 (Deck builder behaviour checklist), 03 (ADR: Svelte deck builder)

**Status:** ready-for-agent

- [ ] The new route shows the main and sideboard lists with totals and prices for a saved deck and for a new deck
- [ ] The route is private, and another user's deck id answers like a missing deck (web tests, including the auth and ownership tests)
- [ ] It mounts and unmounts correctly with SPA navigation (checked in a browser)
- [ ] The inline-JS test, the CSP and the static-image test still pass; `uv run pytest --cov`, ruff, mypy and the type check pass
- [ ] `docs/dev/frontend.md` describes the build and the mount
