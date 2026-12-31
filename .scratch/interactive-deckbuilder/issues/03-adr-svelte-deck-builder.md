# 03: ADR: Svelte deck builder inside the Jinja page

**What to build:** An ADR in `docs/adr/` that the owner approves before any Svelte code is written. It records these decisions and their alternatives:

- Svelte, written in TypeScript, mounted inside the existing Jinja deck page. No SvelteKit and no Node server.
- The build tool, and whether the build output is committed or built in CI or at install time, so that `uv sync` and `magic-collector serve` keep working without Node on the server. Also how the output gets the static `?v=` cache busting and fits the service worker.
- Which JSON endpoints the builder needs. Reuse the existing routes where possible. Any new endpoint stays private, owner-scoped, CSRF-protected on writes and goes through blueprint → service → repository. It is not an open card-data API.
- How the component mounts and unmounts during SPA navigation, with no leaked listeners or state.
- Where the new builder lives until cut-over. Proposal: a separate private route next to the old builder, removed at cut-over.
- How the CSP stays as strict as it is now (no inline scripts or styles, no CDN, no `unsafe-eval`), and how Svelte's style output fits that.
- How the Svelte code is tested (pure TS helpers on Node's test runner, components in the browser).
- Also record the Node/TypeScript dev tooling that ticket 01 added (`package.json`, `tsc` strict JSDoc checks, Node 22): `dependencies.md` asks for an ADR for a larger dependency choice, and ticket 01 did not write one.

Spec: `../spec.md` (Part 2, ADR). The JS tooling from ticket 01 is the starting point.

**Blocked by:** 01 (Type-check every app script with tsc)

**Status:** done

- [x] The ADR covers every decision above, with the alternatives it rejected
- [x] It respects the existing ADRs (layering, security model, compliance)
- [x] The owner has approved it (record the date in the ADR)

## Comments

### 2026-12-31: ADR drafted

`docs/adr/0009-svelte-deck-builder.md`, status **proposed**. Waiting for the owner's approval (record the date in the ADR, then set this ticket to resolved). Points for the owner to check: the committed bundle with the CI diff check, the new `POST /api/deck/draft_view` endpoint, the extended answer of `POST /deck/<id>/cards`, the `/deck/<id>/builder` route until cut-over, and the `mc:page-leave` event in `spa.js`. Open risk for ticket 04: whether `svelte-check` works with TypeScript 7.x.

### 2026-12-31: approved

The owner approved ADR 0009 as written (review fixes included). The ADR is accepted; tickets 04 to 08 are unblocked by this ticket.
