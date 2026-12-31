# Dependencies

How dependencies are chosen, locked, audited and upgraded. uv manages them; `pyproject.toml` lists them and `uv.lock` pins every version. The one exception is the dev-only JavaScript tooling (see [Node tooling](#node-tooling)).

## Adding a dependency

```bash
uv add <package>             # runtime dependency
uv add --dev <package>       # tool for development (dev group)
```

Commit `pyproject.toml` and `uv.lock` together. Pre-commit runs `uv lock --check`, so a lockfile that does not match fails. Prefer the standard library or an existing dependency; record a larger choice in an ADR (see ADR 0006). Front-end libraries are vendored under `static/vendor/` with their version in the folder name; no CDN, because the CSP allows only this site. The one exception is the Svelte runtime: it is compiled into the deck builder bundle (`static/build/`) and pinned by `package-lock.json` (ADR 0009).

## Upgrading

```bash
uv lock --upgrade-package <package>   # one package
uv lock --upgrade                     # everything
uv sync
uv run pytest
```

Dependabot opens weekly pull requests for uv, npm and the GitHub Actions (pinned by commit hash).

## Node tooling

TypeScript type-checks `static/js/` (`docs/dev/frontend.md`, Type checks), and Vite builds the Svelte deck builder (`frontend/deck-builder/`, `docs/dev/frontend.md`, Deck builder). It is a dev tool only: the bundle is committed, so the app, `uv sync` and `magic-collector serve` never need Node. The choice, and the Svelte deck builder built with the same tooling, are recorded in [ADR 0009](../adr/0009-svelte-deck-builder.md).

- `package.json` lists the tools under `devDependencies` with exact versions (TypeScript, Svelte, Vite and its Svelte plugin, svelte-check with the TypeScript 7 content mapper, the Node 22 types); `package-lock.json` pins the whole tree, including the native packages of macOS and Linux. Node is pinned to an exact 22.x release by `.nvmrc` (CI uses it) and to `>=22.18 <23` by `engines`: the bundle must build the same everywhere, and the helper tests need Node's type stripping.
- Install with `npm ci` (never `npm install` in CI). Add or upgrade with `npm install --save-dev --save-exact <package>@<version>`, then run `npm run build`, `npm run typecheck` and `uv run pytest`, and commit both files with the rebuilt `static/build/`.
- `npm audit` checks the tree. Only the Svelte runtime reaches the browser.

## Audit

`uv run pip-audit` checks the locked versions against known vulnerabilities; CI runs it on every push. Fix a finding by upgrading the package. If no fixed version exists, record why it is accepted in the pull request, ignore it in CI with `--ignore-vuln` and list it below.

Accepted findings (remove each as soon as a fixed release is out):

| Finding | Package | Why it is accepted | Since |
|---|---|---|---|
| CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9) | pillow 13.0.0 (latest; no fix yet) | Crash in `ImageMath` integer divide/modulo on a crafted TIFF. The app never uses `ImageMath`, and `storage/uploads.py` opens uploads with only the JPEG, PNG, WebP and GIF decoders, so a TIFF is never parsed. | 2026-12-29 |

Locally, run the audit with the same ignores as CI: `uv run pip-audit --skip-editable --ignore-vuln GHSA-rr9w-vmjp-9cg9 --ignore-vuln CVE-2026-137940`.
