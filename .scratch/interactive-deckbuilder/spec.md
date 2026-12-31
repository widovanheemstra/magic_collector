# Interactive Deckbuilder: type-checked JavaScript and a Svelte deck builder

Status: ready-for-agent (triaged 2026-12-31; Part 2 code is gated by owner approval of the ADR, ticket 03)

## Goal
Prepare for much richer interaction in deck building. Type-check the existing
JavaScript, and rebuild ONLY the deck builder in Svelte. The rest of the app stays
server-rendered Jinja with plain JavaScript. The backend stays Python/Flask.

## Read first
AGENTS.md, docs/dev/frontend.md, docs/dev/security.md, docs/dev/compliance.md,
docs/dev/testing.md, docs/adr/.

## Part 1: type checks for existing JavaScript (independent, do this first)
- Add `// @ts-check` and JSDoc types to the files in static/js/ (not vendor/).
  Start with pages/deck-view.js, selection-mode.js and core.js.
- Check with `tsc --noEmit`. No build step: the browser receives the same files.
- Pin the Node tooling with a lockfile. Run the check in CI.
- Do not change behaviour. Report real bugs that the check finds.

Done when: the check passes for every file, without blanket `any` or `@ts-ignore`,
and existing tests pass.

## Part 2: deck builder in Svelte (after part 1)
First write an ADR and have the owner approve it before any code. It must decide:
- Svelte mounted inside the existing Jinja page (no SvelteKit, no Node server),
  written in TypeScript.
- Build tool, and whether build output is committed or built in CI/at install, so
  that `uv sync` and `magic-collector serve` keep working.
- Which JSON endpoints the builder needs, reusing existing routes where possible.
- How the component mounts and unmounts with the SPA navigation (static/js/spa.js).

Then:
1. Rebuild the current deck builder with the same behaviour. List that behaviour
   first and use the list as the acceptance checklist.
2. Keep the blueprint -> service -> repository layers. No business rules that exist
   only in the client.
3. Remove the replaced code only after the checklist passes in a browser.

## Constraints
- All routes stay private and owner-scoped; CSRF on every write.
- No inline JS or CSS; no external CDN; do not weaken the Content-Security-Policy.
- No open card-data API. Never crop or alter full card images.
- Update docs/dev/frontend.md and AGENTS.md (they now say: no build step, no framework).

## Out of scope (separate tickets, owner to specify)
New interaction features, for example drag and drop, live deck statistics, undo/redo,
offline use.

## Done when
`uv run pytest --cov`, ruff, mypy and the type check pass; the checklist is verified
in a browser; the report states what was not verified.

## Comments

### Triage 2026-12-31

Verdict: **ready-for-agent**. The goal, the constraints and the done criteria are clear. Part 1 can be done by an agent from start to finish. Part 2 has one human gate: the owner must approve the ADR (ticket 03, `ready-for-human`) before any Svelte code is written.

Owner decisions taken during triage:
- **Type-check strictness:** `strict: true` in the tsconfig (null checks, noImplicitAny).
- **Node version:** pinned to 22 with `engines` in `package.json` and a `.nvmrc`. CI reads the version from `.nvmrc`, so local work and CI match.

Notes:
- The spec says Part 2 comes "after part 1". In the tickets, only the Svelte code (ticket 04 onward) waits for Part 1. The behaviour checklist (02) can run beside it, and the ADR (03) waits only for the JS tooling of 01.
- Until cut-over, the new builder runs on a separate private route. This is proposed in ticket 03 and decided in the ADR.
- `sw.js` runs as a service worker and needs the WebWorker lib types, not the DOM ones (a separate tsconfig or a lib override).
- Not part of this spec: the CI `pull_request` trigger filters on `main`, but the default branch is `master`. Pushes still run CI.

Tickets: `issues/01` to `issues/08`.

