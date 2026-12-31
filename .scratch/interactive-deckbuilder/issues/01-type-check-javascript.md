# 01: Type-check every app script with tsc

**What to build:** Every script under `static/js/` (not `vendor/`) is type-checked by `tsc --noEmit` through `// @ts-check` and JSDoc types. The browser still gets exactly the same files: there is no build step and no compile output. Behaviour stays the same. Start with the deck builder page script, selection mode and core, then do the rest of the shared scripts and page scripts.

- The Node tooling (TypeScript) is pinned in a `package.json` with a committed lockfile. Install it with `npm ci`. Node 22 is pinned with `engines` and a `.nvmrc`, and CI's setup-node reads `.nvmrc` (owner decision at triage).
- The tsconfig checks JavaScript only (`allowJs` + `checkJs`, `noEmit`) with `strict: true` (owner decision at triage). `sw.js` is checked against the WebWorker lib, not the DOM lib. It includes the whole `static/js/` tree except `vendor/`, not a hand-kept file list.
- One shared declaration file types the `window.mc*` globals (`mcPageData`, `mcActions`, `mcReady`, `mcCurrencySymbol`, `mcManaPipsHtml`, `esc`, ...) and the vendored globals that the scripts use (Bootstrap, lucide).
- CI runs the check. A pytest wrapper, like the existing JS test runner, runs it locally too and is skipped when Node or the installed tooling is missing.
- Report every real bug that the check finds (file, line, what goes wrong). Do not fix behaviour in this ticket unless the owner agrees.

Spec: `../spec.md` (Part 1).

**Blocked by:** None (can start immediately)

**Status:** done

- [x] `tsc --noEmit` with `strict: true` passes for every file in `static/js/` except `vendor/`
- [x] No blanket `any`, no `@ts-ignore` / `@ts-nocheck`; each `@ts-expect-error` (if any) gives its reason
- [x] The tooling is pinned by a lockfile; CI runs the check on every push
- [x] The existing pytest suite and JS tests pass; the served files are byte-for-byte what the browser runs (no build output)
- [x] `docs/dev/frontend.md`, `docs/dev/testing.md` and the AGENTS.md command list explain how to run the check
- [x] The report lists the real bugs found, or says that none were found

## Comments

### Done (2026-12-31)

TypeScript 7.1.2 (exact pin, `package-lock.json`), Node 22 (`.nvmrc`, `engines`). `tsconfig.json` checks every script in `static/js/` except `sw.js` and `vendor/` with the DOM types; `tsconfig.sw.json` checks `sw.js` with the WebWorker types. Shared globals, the vendored Bootstrap/lucide parts, page-data blocks and the JSON answers the scripts read are typed in `typings/globals.d.ts` (the answers mirror `schemas/responses.py`). Before: ~590 strict errors; after: 0. No `any`, no `@ts-ignore` / `@ts-nocheck` / `@ts-expect-error`.

Behaviour is unchanged. The edits are JSDoc types and casts. Where a value had to become a `string`, `String(x)` gives the same coercion the DOM did. Where a narrowed value is used inside a function declaration, it is copied into a `const`. `sw.js` uses a `ServiceWorkerGlobalScope` alias of `self`. Each file passes `node --check`, and a scan found no line where a new leading cast joins the line before it (ASI).

Real bugs the check (and the reading it forced) found. None are fixed, as the ticket asks:

1. **Deck builder, saved deck: add from search and move trigger the browser's "Leave site?" prompt.** `bindAddResults` and the row "move" action call `markDirty()` and then `location.reload()`. The leave-page guard now reports dirty, so the `beforeunload` handler in `spa.js` cancels the unload and the browser asks. The change itself is already saved on the server. (Found by reading; not checked in a browser.)
2. **Deck builder: a validation error shows an empty alert.** The routes answer an `ErrorsResponse` (`message: ""`, the details in `errors`). The scripts show `alert(d.message)`, so the alert is empty. The same pattern appears in `cards.js`, `card-detail.js`, `group-detail.js` and `add-cards.js`.
3. **Set page: "Refresh from Scryfall" stays disabled after a failure.** `fetchCards` disables the button and re-enables it on no path (failure answer or network error).
4. **No `.catch` on two writes.** "Add a copy" on the card page and "Delete binder" on the binder page: a network error becomes an unhandled rejection, and the user gets no message.
5. **Deck builder export leaks a blob URL.** `URL.createObjectURL` is never revoked; selection-mode export does revoke it.
6. **Tile picker: a card without a name gets `alt`/`title` "null".** `PickerResult.name` is nullable.
7. **Service worker: offline with nothing cached, `respondWith` gets `undefined`.** The request fails, as it would without the worker, but the worker logs a TypeError.

Dead code (not bugs): `settings.js` `handleAction` has `readyText` and `redirect` parameters that no caller uses. `theme-demo.js` registers `demo-theme` twice.
