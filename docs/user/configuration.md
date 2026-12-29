# Configuration

Settings come from environment variables or a `.env` file in the folder you start the app from (copy `.env.example`). Names are not case sensitive. An invalid value stops the app at startup with a message that names the setting.

| Setting | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `sqlite:///magic_collector.db` | Where the data is stored. Only SQLite is supported now. The old `DATABASE=<path>` variable still works. |
| `SECRET_KEY` | generated once (local) | Signs the session cookie and the CSRF tokens. When it is empty and `HOST` is a loopback address, the app generates a key once and keeps it in `<INSTANCE_DIR>/secret_key` (file mode 600), so sessions survive a restart. On any other host the app refuses to start without it. |
| `DEBUG` | `false` | Flask debug mode. The app refuses to start with `DEBUG=true` unless `HOST` is a loopback address, because the debugger lets anyone who can reach it run code. |
| `HOST` | `127.0.0.1` | Address the server listens on. |
| `PORT` | `5001` | Port the server listens on (1 to 65535). |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL`. |
| `INSTANCE_DIR` | `instance` | Folder for files of this install that are not code: the generated secret key and, by default, uploads. Git ignores `instance/`. |
| `UPLOAD_DIR` | `<INSTANCE_DIR>/uploads` | Folder for uploaded binder and deck tile images. Keep it outside the code tree. |
| `AUTH_MODE` | `accounts` | `accounts`: users log in (see [accounts.md](accounts.md)). `local-single-user`: no login; every request acts as one built-in user. The app refuses `local-single-user` when `HOST` is not a loopback address. |
| `ALLOW_SIGNUP` | `false` | Let visitors create their own account on `/signup`. When it is off, accounts come from `magic-collector create-user`. |
| `LOCAL_USERNAME` | `local` | Name of the built-in user in `local-single-user` mode. It is created on first use, without a password. |
| `RATE_LIMIT_ENABLED` | `true` | Turn the rate limits below on or off. |
| `RATE_LIMIT_SCRYFALL` | `10 per minute` | Limit per client address on the routes that call Scryfall (sync sets, refresh cards, update prices, add a set). |
| `RATE_LIMIT_API` | `120 per minute` | Limit per client address on the public JSON endpoints (card names, card search, deck search). |
| `RATE_LIMIT_LOGIN` | `10 per minute` | Limit per client address on login and sign-up posts, against password guessing. |
| `RATE_LIMIT_STORAGE` | `memory://` | Where the limiter counts requests. `memory://` is right for one process; a hosted setup with several processes needs a shared store, for example `redis://...`. |
| `MAX_UPLOAD_MB` | `5` | Largest request body the app accepts, uploads included, in megabytes (1 to 100). A bigger request gets HTTP 413. |

Create the database with `uv run magic-collector db upgrade` (see [installation.md](installation.md)), then run the app with `uv run magic-collector run` (or `uv run app.py`).
