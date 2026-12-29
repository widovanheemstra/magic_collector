# Running locally

How to start, stop and use the app on your own computer.

## Start the app

Create or upgrade the database once (see [installation.md](installation.md)), then start a server:

```bash
uv run magic-collector serve   # waitress, a production server: use this for everyday use
uv run magic-collector run     # Flask's development server: auto-reload and, with DEBUG=true, the debugger
```

Both listen on `http://127.0.0.1:5001` by default (`HOST` and `PORT`, see [configuration.md](configuration.md)). `serve` refuses to start with `DEBUG=true`. `serve --threads 8` changes the number of worker threads (default 4).

## Stop the app

Press `Ctrl+C` in the terminal where it runs.

## Where your data lives

- The database: `magic_collector.db` in the folder you start the app from (`DATABASE_URL`).
- Uploaded tile images: `instance/uploads/` (`UPLOAD_DIR`).
- The generated secret key: `instance/secret_key` (`INSTANCE_DIR`). Deleting it signs everyone out.

Back up the database file and the `instance/` folder together.
