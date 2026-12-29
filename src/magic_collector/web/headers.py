"""Security headers on every response and the session cookie flags.

The Content-Security-Policy is enforced and strict (ticket 26): scripts,
styles, fonts and requests only from this site; images also from Scryfall's
image hosts and ``data:`` (upload previews, Bootstrap's inline SVG icons).
Templates carry no inline scripts or styles, so no nonce or hash is needed.
A route may set its own policy (the upload route, the debug theme demo).
"""

from flask import Flask, Response

from magic_collector.config import Settings

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' https://cards.scryfall.io https://svgs.scryfall.io data:; "
    "font-src 'self'; connect-src 'self'; manifest-src 'self'; worker-src 'self'; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
)
# Only the debug-only /theme-demo page: Font Awesome and Google Fonts from their CDNs,
# and the demo's inline style attributes.
THEME_DEMO_CSP = (
    "default-src 'self'; script-src 'self'; "
    "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com https://fonts.googleapis.com; "
    "font-src 'self' https://cdnjs.cloudflare.com https://fonts.gstatic.com; "
    "img-src 'self' https://cards.scryfall.io https://svgs.scryfall.io data:; "
    "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; "
    "object-src 'none'"
)
PERMISSIONS_POLICY = (
    "camera=(), microphone=(), geolocation=(), payment=(), usb=(), "
    "interest-cohort=(), browsing-topics=()"
)


def _add_headers(response: Response) -> Response:
    headers = response.headers
    headers.setdefault("X-Content-Type-Options", "nosniff")
    headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    headers.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
    headers.setdefault("X-Frame-Options", "DENY")
    headers.setdefault("Content-Security-Policy", CSP)
    return response


def init_app(app: Flask, settings: Settings) -> None:
    """Add the headers to every response and harden the session cookie."""
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        # Locally the app is served over plain http; anywhere else it must be https.
        SESSION_COOKIE_SECURE=not settings.is_local,
    )
    app.after_request(_add_headers)
