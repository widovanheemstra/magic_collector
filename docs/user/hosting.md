# Hosting

How to run the app on a server for other people. Hosting is not a supported setup yet (spec decision D11: local use first); the app is built so it can be hosted later. This page lists what is already in place and what you must set.

## Requirements

- Python 3.13 or later and uv, or a container with them.
- A reverse proxy that terminates TLS (HTTPS) in front of `magic-collector serve` (waitress). Browsers only install the app and keep the secure session cookie on HTTPS.
- A persistent folder for the database file and `instance/` (uploads and the generated secret key), with backups.
- Run `uv run magic-collector db upgrade` on every upgrade, before the new version starts.

## Settings that matter online

See [configuration.md](configuration.md) for each one.

- `HOST=0.0.0.0` (or the proxy-facing address) and `PORT`.
- `SECRET_KEY`: required on a non-loopback host; the app refuses to start without it. Keep it secret and stable.
- `AUTH_MODE=accounts` (the only mode allowed on a non-loopback host). Keep `ALLOW_SIGNUP=false` unless strangers may create accounts.
- `DEBUG=false` (debug is refused on a non-loopback host).
- `DATABASE_URL`, `UPLOAD_DIR` and `INSTANCE_DIR` on the persistent volume.
- `RATE_LIMIT_STORAGE`: `memory://` is right for one process. More than one process needs a shared store (for example `redis://...`).

Off a loopback host, cookies get the `Secure` flag. The app sends a strict Content-Security-Policy and the other security headers itself ([docs/dev/security.md](../dev/security.md)).

## Scryfall and Wizards rules when public

A public instance must follow the rules in [docs/dev/compliance.md](../dev/compliance.md) (C1–C14):

- Card, set and search pages stay public and free; the app does not sell or paywall Scryfall or Wizards content.
- The JSON endpoints are rate limited and are not an open card-data API.
- Keep the Fan Content disclaimer in the footer of every page.
- Do not use Wizards or Scryfall logos as branding.
