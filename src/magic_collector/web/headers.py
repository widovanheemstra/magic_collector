"""Security headers on every response and the session cookie flags.

The Content-Security-Policy for scripts and styles is report-only until the
inline JavaScript is gone (ticket 26 enforces it). ``frame-ancestors``,
``base-uri``, ``form-action`` and ``object-src`` are enforced now.
"""

from flask import Flask, Response

from magic_collector.config import Settings

ENFORCED_CSP = "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
STRICT_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' https://cards.scryfall.io https://svgs.scryfall.io data:; "
    "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
    "form-action 'self'; object-src 'none'"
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
    headers.setdefault("Content-Security-Policy", ENFORCED_CSP)
    headers.setdefault("Content-Security-Policy-Report-Only", STRICT_CSP)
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
