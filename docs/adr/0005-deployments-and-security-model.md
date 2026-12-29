# Supported deployments and the security model

The app must run **locally now** and be ready to run **online later** as a website that works like an app on phones. Hosting itself (platform, TLS proxy, backups) is parked. We decided to build the security model for the online case from the start and let local use switch parts off explicitly. Spec decisions D3, D11, D12 and D14: [spec](../../.scratch/restructure-and-harden/spec.md).

## Decision

- **CSRF protection** on every state-changing request, and no state changes over GET.
- **Strict Content-Security-Policy** and the other security headers. Inline JavaScript moves into static modules first; third-party assets are pinned with SRI hashes.
- **Safe uploads:** raster images only (no SVG), checked by content, size-limited, stored in a configurable upload folder outside the code tree.
- **Rate limits** on login and on every route that reaches Scryfall, so our server cannot be used to hammer Scryfall.
- **Errors never leak exception text** to the client; cookies are `Secure`, `HttpOnly` and `SameSite`; the app runs behind a reverse proxy with a production WSGI server, and refuses debug mode on a non-loopback host.
- **Login:** Flask-Login sessions and argon2 password hashes. Users are created with the CLI; self-service sign-up is a setting that is off by default.
- **Local single-user mode:** `AUTH_MODE=local-single-user` skips the login and uses one built-in user. It only works when the app is bound to a loopback address, so local use stays as simple as today.

## Considered Options

- **Local only, no hardening.** Rejected: CSRF and GET-triggered changes can be exploited from any website even when the app listens on `127.0.0.1`.
- **Only a hosted multi-user service.** Rejected: the owner's main use is local, and a login on a personal machine is friction.
- **Choose a hosting platform now.** Rejected: parked (D11); nothing in the decision depends on the platform.

## Consequences

- Security tickets (22–24, 26, 28) apply to local use too, apart from the login, which local single-user mode skips.
- The public-access rules of the Scryfall and Wizards terms (C11, C13, C14) apply as soon as the site is online; see [ADR 0008](0008-scryfall-and-fan-content-compliance.md).
- Findings S1–S15 and their fixes are listed in the proposal ([proposal §2.2](../../.scratch/restructure-and-harden/proposal.md)).
