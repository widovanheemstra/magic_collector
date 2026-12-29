# Configuration

Settings come from environment variables or a `.env` file in the folder you start the app from (copy `.env.example`). Names are not case sensitive. An invalid value stops the app at startup with a message that names the setting.

| Setting | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `sqlite:///magic_collector.db` | Where the data is stored. Only SQLite is supported now. The old `DATABASE=<path>` variable still works. |
| `SECRET_KEY` | random per start | Signs cookies. Set a fixed value if you want sessions to survive a restart. |
| `DEBUG` | `false` | Flask debug mode. The app refuses to start with `DEBUG=true` unless `HOST` is a loopback address, because the debugger lets anyone who can reach it run code. |
| `HOST` | `127.0.0.1` | Address the server listens on. |
| `PORT` | `5001` | Port the server listens on (1 to 65535). |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL`. |

Create the database with `uv run magic-collector db upgrade` (see [installation.md](installation.md)), then run the app with `uv run magic-collector run` (or `uv run app.py`).
