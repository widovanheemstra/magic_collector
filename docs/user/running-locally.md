# Running locally

How to start, stop and use the app on your own computer.

## Start the app

Create or upgrade the database once (see [installation.md](installation.md)), then start a server:

```bash
uv run magic-collector serve   # waitress, a production server: use this for everyday use
uv run magic-collector run     # Flask's development server: auto-reload and, with DEBUG=true, the debugger
```

Both listen on `http://127.0.0.1:5001` by default (`HOST` and `PORT`, see [configuration.md](configuration.md)). `serve` refuses to start with `DEBUG=true`. `serve --threads 8` changes the number of worker threads (default 4).

## Logging in

With `AUTH_MODE=local-single-user` (the setting in `.env.example`) there is no login: you are the built-in `local` user. It works only on a loopback host. With `AUTH_MODE=accounts` you log in at `/login`; create accounts with `magic-collector create-user`. See [accounts.md](accounts.md).

## Command line

| Command | What it does |
| :--- | :--- |
| `magic-collector serve [--threads N]` | Production server (waitress). |
| `magic-collector run` | Flask development server. |
| `magic-collector db upgrade` | Create or upgrade the database. |
| `magic-collector create-user NAME [--admin] [--email E] [--password-stdin]` | Create an account. |
| `magic-collector set-password NAME [--password-stdin]` | Set a password. |
| `magic-collector load-bulk [-y]` | Load every set and card from Scryfall's bulk data file. |
| `magic-collector backfill-a-prefix` | Normalize stored "A-" Arena card names (safe to repeat). |
| `magic-collector move-uploads` | Move tile uploads from older versions into `UPLOAD_DIR` (safe to repeat). |

## Stop the app

Press `Ctrl+C` in the terminal where it runs.

## Where your data lives

- The database: `magic_collector.db` in the folder you start the app from (`DATABASE_URL`).
- Uploaded tile images: `instance/uploads/` (`UPLOAD_DIR`).
- The generated secret key: `instance/secret_key` (`INSTANCE_DIR`). Deleting it signs everyone out.

Back up the database file and the `instance/` folder together.
