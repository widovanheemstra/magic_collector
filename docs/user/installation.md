# Installation and upgrading

## First install

```bash
uv sync
uv run magic-collector db upgrade   # creates magic_collector.db (or the file in DATABASE_URL)
uv run magic-collector create-user <name> --admin   # skip with AUTH_MODE=local-single-user
uv run magic-collector serve
```

Requirements: [uv](https://docs.astral.sh/uv/) (it fetches Python 3.13 or later). Node.js (22, see `.nvmrc`) is only needed for development: the JavaScript tests and the type check of the browser scripts (`npm ci`, then `npm run typecheck`).

`db upgrade` creates every table, the built-in `local` user and its "My Collection". In `AUTH_MODE=accounts` (the default) you log in, so create a user first; with `AUTH_MODE=local-single-user` (what `.env.example` sets) there is no login and you use the `local` user. See [accounts.md](accounts.md). The app does not create or change tables by itself. If the database is missing or out of date, `run` stops with a message that tells you to run `db upgrade`.

## Upgrading to a new version

After you pull new code, run:

```bash
uv sync
uv run magic-collector db upgrade
```

It is safe to run more than once.

## Using a database from an older version

If you already have a `magic_collector.db` from before Alembic was added, run `uv run magic-collector db upgrade` once. It sees the old tables, records the starting revision (`0001_baseline`) and **does not change your data**. Back up the file first anyway:

```bash
cp magic_collector.db magic_collector.db.bak
```

Revision `0005_owner_id` gives all existing collection rows, binders, decks and settings to the first user (the `local` user when there is none). In accounts mode, run `uv run magic-collector set-password local` to log in as that user and see your data.

A database from before the single-pool collection change (binders with their own quantities) is not adopted. The command stops and tells you so. Start the previous release once (it converts the database when it runs), then run `db upgrade` with this version.

## Where the database is

`DATABASE_URL` (default `sqlite:///magic_collector.db`) in the environment or `.env`. See [configuration.md](configuration.md).

## Uploaded tile images from an older version

Older versions stored uploaded binder and deck images in `src/magic_collector/static/group_images/` and `static/deck_images/`. They now live in `UPLOAD_DIR` (default `instance/uploads/`). Run this once after upgrading:

```bash
uv run magic-collector move-uploads
```

Each image is checked and moved, and its binder or deck is updated. SVG images are no longer accepted, so a tile that used one loses its image (the old file stays where it was). Upload a JPEG, PNG, WebP or GIF instead.

## Backup and restore

Stop the app, then copy the database file and the `instance/` folder (uploads and the secret key):

```bash
cp magic_collector.db magic_collector.db.bak
cp -R instance instance.bak
```

To restore, stop the app and copy them back. A backup from an older version is upgraded by `db upgrade`.
