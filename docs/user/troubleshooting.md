# Troubleshooting

Common problems and how to fix them.

## The app does not start

- **"SECRET_KEY must be set"**: `HOST` is not a loopback address. Set `SECRET_KEY` to a long random value (`python -c "import secrets; print(secrets.token_hex(32))"`), or use `HOST=127.0.0.1`.
- **"AUTH_MODE=local-single-user is only allowed on a loopback host"** or **debug refused**: single-user mode and `DEBUG=true` only work on `127.0.0.1`, `::1` or `localhost`. Use `AUTH_MODE=accounts` and `DEBUG=false` on any other host.
- **Address already in use**: another program uses port 5001. Stop it, or start on another port with `PORT=5002` in `.env`.
- **`magic-collector: command not found`**: run `uv sync` once, then use `uv run magic-collector ...`.

## The database is behind

`run` and `serve` stop with "The database ... is missing or behind this version". Run `uv run magic-collector db upgrade` (back up the file first). If `db upgrade` says the database "predates the baseline schema", it is from before the single-pool collection: start the previous release once, then run `db upgrade` again. See [installation.md](installation.md).

## I cannot log in

- The message "Wrong username or password" is the same for an unknown user and a wrong password, on purpose.
- An administrator resets a password with `uv run magic-collector set-password <name>`.
- After an upgrade from a version without accounts, your old data belongs to the user `local`, which has no password. Give it one with `uv run magic-collector set-password local`, or use `AUTH_MODE=local-single-user` on your own computer.
- After 10 failed attempts in a minute, login answers "Too many requests" (`RATE_LIMIT_LOGIN`). Wait a minute.
- Deleting `instance/secret_key` signs everyone out; it is generated again.

## Scryfall errors and rate limits

- **"Scryfall is rate limiting us (HTTP 429)"**: Scryfall asked the app to slow down. The app already waited and retried. Wait a few minutes before you fetch again.
- **HTTP 429 from the app itself** on fetch or refresh buttons: the app limits how often its Scryfall routes are used (`RATE_LIMIT_SCRYFALL`, default 10 per minute) to stay inside Scryfall's rules.
- **Prices do not change after "Update prices"**: prices are refreshed at most once per 24 hours per card; the answer reports those cards as skipped. This cannot be forced.
- **Scryfall cannot be reached** (HTTP 502 page): check the network connection and try again.

## A page says "not found" for my binder or deck

Binders and decks are per user. When you are logged in as another user, someone else's binder or deck does not exist for you: a binder link takes you back to your collection with the message "That binder does not exist (any more)", and a deck link shows "not found". Log in as the owner.

## An uploaded image is refused

Only JPEG, PNG, WebP and GIF up to `MAX_UPLOAD_MB` (default 5 MB) and 4096 px per side are accepted; SVG never is. A tile URL must be a Scryfall card image, or an upload that one of your own binders or decks already uses; another user's upload URL is refused. See [features.md](features.md).
