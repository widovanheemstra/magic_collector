# Interactive Deckbuilder: type-checked JavaScript and a Svelte deck builder

Status: needs-triage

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
