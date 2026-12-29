# Dependencies

How dependencies are chosen, locked, audited and upgraded. uv manages them; `pyproject.toml` lists them and `uv.lock` pins every version.

## Adding a dependency

```bash
uv add <package>             # runtime dependency
uv add --dev <package>       # tool for development (dev group)
```

Commit `pyproject.toml` and `uv.lock` together. Pre-commit runs `uv lock --check`, so a lockfile that does not match fails. Prefer the standard library or an existing dependency; record a larger choice in an ADR (see ADR 0006). Front-end libraries are vendored under `static/vendor/` with their version in the folder name; no CDN, because the CSP allows only this site.

## Upgrading

```bash
uv lock --upgrade-package <package>   # one package
uv lock --upgrade                     # everything
uv sync
uv run pytest
```

Dependabot opens weekly pull requests for uv and for the GitHub Actions (pinned by commit hash).

## Audit

`uv run pip-audit` checks the locked versions against known vulnerabilities; CI runs it on every push. Fix a finding by upgrading the package. If no fixed version exists, record why it is accepted in the pull request.
