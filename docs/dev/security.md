# Security

The security model of the app and the rules for changes. The code lives in `web/security.py` (secret key, CSRF, safe redirects), `web/errors.py` (error answers), `web/headers.py` (security headers) and `storage/uploads.py` (uploads).

## Threat model

The app runs locally today and is built to be hosted later (spec D3). It guards against:

- another web site making the browser change data (CSRF);
- a script injected through card data, a deck name or an upload (XSS);
- an upload that is not really an image, or one that is too big;
- error answers that leak stack traces, SQL or file paths;
- abuse of the routes that call Scryfall, which would break Scryfall's rate limits (C3, C13).

## CSRF and sessions

- `flask-wtf`'s `CSRFProtect` is on for the whole app. Every POST, PUT, PATCH and DELETE needs a valid token, or the app answers 400.
- HTML forms send the token in a hidden field: `<input type="hidden" name="csrf_token" value="{{ csrf_token() }}">`. A test fails when a `method="POST"` form in a template has no such field.
- Scripts never add the token by hand. `static/js/csrf.js` wraps `fetch` once. Every same-origin request with a method other than GET/HEAD/OPTIONS then gets an `X-CSRFToken` header, with the value read from `<meta name="csrf-token">` in `base.html`. A cross-origin request never gets the token.
- The token lives as long as the session (`WTF_CSRF_TIME_LIMIT = None`), so a page left open for hours can still save.
- A failed check answers JSON (`{"success": false, "message": ...}`) to scripts and the `error.html` page to a form post, both with HTTP 400.
- The secret key signs the session and the tokens. See `SECRET_KEY` in [configuration.md](../user/configuration.md): locally it is generated once into `instance/secret_key` (mode 600); on a non-loopback host the app refuses to start without it.
- Tests: the `client` fixture sends a valid token with every write, so a test reads like a real browser. The `raw_client` fixture sends none, for tests of the protection itself (`tests/web/test_csrf.py`).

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

To be written (ticket 23).

## Headers and CSP

To be written (tickets 24 and 26).
