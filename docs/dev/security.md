# Security

The security model of the app and the rules for changes. The code lives in `web/security.py` (secret key, CSRF, safe redirects), `web/errors.py` (error answers), `web/headers.py` (security headers), `web/auth.py` (login and the login guard) and `storage/uploads.py` (uploads).

## Threat model

The app runs locally today and is built to be hosted later (spec D3). It guards against:

- another web site making the browser change data (CSRF);
- a script injected through card data, a deck name or an upload (XSS);
- an upload that is not really an image, or one that is too big;
- error answers that leak stack traces, SQL or file paths;
- someone using another person's collection, or guessing passwords;
- abuse of the routes that call Scryfall, which would break Scryfall's rate limits (C3, C13).

## CSRF and sessions

- `flask-wtf`'s `CSRFProtect` is on for the whole app. Every POST, PUT, PATCH and DELETE needs a valid token, or the app answers 400.
- HTML forms send the token in a hidden field: `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`. A test fails when a `method="POST"` form in a template has no such field.
- Scripts never add the token by hand. `static/js/csrf.js` wraps `fetch` once. Every same-origin request with a method other than GET/HEAD/OPTIONS then gets an `X-CSRFToken` header, with the value read from `<meta name="csrf-token">` in `base.html`. A cross-origin request never gets the token.
- The token lives as long as the session (`WTF_CSRF_TIME_LIMIT = None`), so a page left open for hours can still save.
- A failed check answers JSON (`{"success": false, "message": ...}`) to scripts and the `error.html` page to a form post, both with HTTP 400.
- The secret key signs the session and the tokens. See `SECRET_KEY` in [configuration.md](../user/configuration.md): locally it is generated once into `instance/secret_key` (mode 600); on a non-loopback host the app refuses to start without it.
- Tests: the `client` fixture sends a valid token with every write, so a test reads like a real browser. The `raw_client` fixture sends none, for tests of the protection itself (`tests/web/test_csrf.py`).

## Login and private routes

- `web/auth.py` runs a `before_request` guard. Every endpoint is **private** unless it is in `PUBLIC_ENDPOINTS` (sets, cards, card detail, search, the card-name lookups, static files, login and sign-up). A new route is therefore private by default. `tests/web/test_accounts.py` requests every route anonymously and fails when one is neither public nor protected.
- An anonymous page request gets a redirect to `/login?next=...`; a script request (`wants_json()`) gets 401. `ANONYMOUS_REDIRECTS` sends `/` to `/sets` instead.
- Passwords: argon2id (`argon2-cffi` defaults) in `services/accounts.py`. Hashes are upgraded on login when the parameters change. An unknown username still costs one hash check, and every failure gives the same message, so neither the answer nor its timing tells which usernames exist. Sign-up gives a generic answer for a taken name.
- `next` after login must be a path on this site (`safe_next`), so login cannot be used as an open redirect.
- The session is cleared on login and logout. Logout is POST only (CSRF-protected).
- Login and sign-up posts are rate limited (`RATE_LIMIT_LOGIN`).
- `AUTH_MODE=local-single-user` signs every request in as the built-in local user through a Flask-Login request loader. `config.py` refuses that mode on a non-loopback host.
- Ownership (ticket 29): every owned query is scoped to the signed-in user (`docs/dev/database.md`, "Ownership in queries"). Another user's rows get exactly the answer a missing row gets (404, or for binder pages a redirect to `/collection`; deletes are a no-op), so ids do not leak. Uploads are served only to the user whose binder or deck uses them. A tile URL may point only at your own uploads: an `/uploads/` URL is accepted only when one of your binders or decks already uses it (`services/tile_images.check_tile_url`, on every binder and deck form). `tests/web/test_ownership.py` checks every owned route.
- Tests: `client` is signed in as the test user (`TEST_USERNAME`); `anon_client` is not. `client.login_as(id)` and `client.logout()` switch users.

## No state changes over GET

A GET request must never change data, because links, prefetching and crawlers follow GET URLs. Routes that change something accept POST only, and a GET on them answers 405. Links that used to change state are now small forms with a button: the currency switch, the theme switch and "Make a deck from this binder". `/refresh_card/<id>` is POST only as well.

## Redirects

Never redirect to a raw `Referer` header or a `next` parameter. Use `security.safe_referrer(fallback)`: it keeps only the path and query of a referrer on this site and otherwise returns the fallback.

## Escaping in JavaScript

- Jinja escapes everything by default. Never use `|safe` on user or Scryfall data. Pass data to scripts with `|tojson` or `data-*` attributes.
- In scripts, build DOM with `textContent` and `createElement`. Where `innerHTML` is still used, every value from the server goes through `esc()` (see [frontend.md](frontend.md)).

## Error handling

- Never put exception text (`str(e)`), stack traces, SQL or file paths in a response. Log the exception with `logger.exception(...)` and answer with a fixed message.
- Catch a specific exception where the code can recover. A bare `except Exception` is allowed only at a boundary that logs and answers a fixed message (for example the NDJSON price-refresh stream, which cannot change its status code after it starts).

## Uploads

- `storage/uploads.py` is the only code that reads or stores an uploaded file. Routes call it through `web/uploads.py` (`prepared_upload()`, then `store()`).
- The content decides, not the file name. Pillow decodes the file (`verify()`, then open again), and the format must be JPEG, PNG, WebP or GIF. SVG is never accepted: it can carry script.
- Limits: each side at most 4096 pixels (a bigger image is also refused as a decompression bomb), at most 200 animation frames, and the whole request at most `MAX_UPLOAD_MB` (default 5 MB). A bigger request gets HTTP 413.
- The image is re-encoded before it is stored, which drops EXIF, GPS and other metadata. Animated GIF and WebP keep their frames.
- Check the image **before** the first write. A refused image then saves nothing, and the file is written only after the binder or deck is committed, so a failed save leaves no orphan file.
- Files go to `UPLOAD_DIR` (default `instance/uploads/`), outside the code tree, under a generated name (`binders/binder-<id>-<random>.<ext>`). The upload's own file name is never used.
- An upload is private. A tile URL that starts with `/uploads/` is accepted only when a binder or deck of the same user already has exactly that `image_url` (the row being edited counts, so re-sending the current URL works). Any other `/uploads/` URL gets one fixed field error on `image_url` (`TileImageRefused`), the same whether the file exists or not. The check runs in the service (`services/tile_images.check_tile_url`), after the schema's host check. The URL that `store()` has just made for a row is written without the check (`collection.set_uploaded_binder_image`, `decks.set_uploaded_cover`).
- Cleanup: a service that drops an upload URL from a row (deleting a binder or deck, or replacing its image with another upload, a URL, a picked card or none) returns the **released** URLs: those no row of any user still uses (`services/tile_images.released_uploads`, `repositories/tile_images.image_in_use`). The blueprint deletes those files with `web/uploads.discard()` only after the unit of work has committed, so a failed change deletes nothing. A file that cannot be removed is logged as a warning and does not change the answer. `storage/uploads.save_image` never deletes files: earlier uploads of the same binder or deck are not removed by name prefix, because another row may still use one. Replacing an upload runs in two units of work: the form change commits and its released URLs are discarded, then the new file is stored and its URL commits, which releases the image it replaced. When that last commit fails, the new file is an orphan (accepted). Accepted gap: when two requests of the same user overlap (one reuses an upload that the other is releasing), the reuse can commit after the file was deleted. The result is a broken tile on the user's own row, not a leak.
- `/uploads/<kind>/<name>` serves only names that match that pattern, with the fixed `Content-Type` of the extension, `X-Content-Type-Options: nosniff` and `Content-Security-Policy: default-src 'none'; sandbox`.
- `magic-collector move-uploads` moves uploads from before ticket 23 (`static/group_images/`, `static/deck_images/`) into `UPLOAD_DIR` with the same checks. An SVG or a missing file is not moved: the tile loses its image, and the old file is left in place.

## Error handling in code

`web/errors.py` answers every error. A script (`fetch`, a JSON body, an `/api/` path) gets `{"success": false, "message": ...}`; a browser gets `error.html`. Both use the status code (400, 404, 405, 413, 422, 429, 500, and 502 when Scryfall cannot be reached). `ScryfallRateLimited` answers 429 and any other `ScryfallError` answers 502, so routes do not catch them only to answer. An unexpected exception is logged with its traceback and answered with a fixed message.

## Headers and CSP

`web/headers.py` adds to every response (a header a route set itself is kept):

| Header | Value |
|---|---|
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `Permissions-Policy` | camera, microphone, geolocation, payment, USB and ad-topic APIs off |
| `X-Frame-Options` | `DENY` |
| `Content-Security-Policy` | the strict policy below (enforced) |

The policy (ticket 26):

```
default-src 'self'; script-src 'self'; style-src 'self';
img-src 'self' https://cards.scryfall.io https://svgs.scryfall.io data:;
font-src 'self'; connect-src 'self'; manifest-src 'self'; worker-src 'self';
frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'
```

It needs no nonce or hash, because templates have no inline scripts (ticket 25) and no inline styles. Keep it that way:

- No `style="..."` and no `<style>` in templates (a test checks). For a value computed on the server, render a `data-*` attribute that `core.js` applies through CSSOM, which the CSP allows: `data-bg` (background image), `data-pct-width`, `data-pct-height`. Show and hide with the `hidden` attribute, not `display:none`.
- Scripts may set `element.style.x`, but never `setAttribute('style', ...)` or `style=` in an HTML string.
- Images come only from this site, `cards.scryfall.io`, `svgs.scryfall.io` and `data:` (upload previews, Bootstrap's built-in SVG icons). For that reason a binder or deck tile URL must be a Scryfall card image or a path on this site; `schemas.requests.check_tile_image_url` refuses other hosts with a field error. A path under `/uploads/` must also pass the owner check (Uploads, above).
- `data:` stays out of `script-src` and `style-src`.
- The upload route sends its own `default-src 'none'; sandbox`. The debug-only `/theme-demo` page sends a looser policy (`THEME_DEMO_CSP`), because it loads Font Awesome and Google Fonts from their CDNs and uses inline styles.

The session cookie is `HttpOnly` and `SameSite=Lax`, and `Secure` when `HOST` is not a loopback address. The `currency` cookie has the same flags.

## Third-party assets

Bootstrap 5.1.3, lucide 0.577.0 and the Barlow fonts are vendored in `static/vendor/` (with their licence files). The files are byte-identical to the upstream releases, so their SRI hashes still match. No page loads a script or stylesheet from a CDN. The only exception is the debug-only `/theme-demo` page, which loads Font Awesome 6.0.0 pinned with an SRI `integrity` hash. A test fails on a CDN script or stylesheet without `integrity` and `crossorigin`. To upgrade a vendored library, replace its folder with the new release (new version in the folder name), update `base.html`, and check every page.

The deck builder bundle (`static/build/`, ADR 0009) is not a vendored release: it is built from `frontend/deck-builder/` and the pinned npm packages, so it has no upstream SRI hash. It is a `'self'` file like the app's own scripts, and CI checks that it is exactly what `npm run build` makes. Its components follow the CSP rules above: no `style=` attribute, no `{@html}`, styles in the external stylesheet (`docs/dev/frontend.md`, Deck builder).

## Rate limits

`web/limits.py` (Flask-Limiter, per client address) limits the routes that call Scryfall (`/fetch_sets`, `/fetch_cards/<set>`, `/refresh_card/<id>`, `/update_collection_prices`, `/add_set_to_collection/<set>`; `RATE_LIMIT_SCRYFALL`) and the public JSON endpoints (`/api/card_names`, `/api/card_by_name`, `/api/card_search`, `/api/deck_advanced_search`, deck warnings, the deck builder's draft view, selection options, database stats; `RATE_LIMIT_API`). This keeps the app inside Scryfall's rules (C3) and stops the JSON endpoints from serving as an open card-data API (C13). Over the limit, the answer is 429 with `Retry-After`. Login and sign-up posts have `@limits.login` (`RATE_LIMIT_LOGIN`). Decorate a new route of either kind with `@limits.scryfall` or `@limits.public_api`.

## Production server

`magic-collector serve` runs waitress, which has no debugger and no reloader. `magic-collector run` is the Flask development server. Debug mode is refused on a non-loopback host (`config.py`), and `serve` refuses it everywhere.
