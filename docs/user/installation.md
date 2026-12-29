# Installation and upgrading

## First install

```bash
uv sync
uv run magic-collector db upgrade   # creates magic_collector.db (or the file in DATABASE_URL)
uv run magic-collector run
```

`db upgrade` creates every table and the default "My Collection" binder. The app does not create or change tables by itself. If the database is missing or out of date, `run` stops with a message that tells you to run `db upgrade`.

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

A database from before the single-pool collection change (binders with their own quantities) is not adopted. The command stops and tells you so. Start the previous release once (it converts the database when it runs), then run `db upgrade` with this version.

## Where the database is

`DATABASE_URL` (default `sqlite:///magic_collector.db`) in the environment or `.env`. See [configuration.md](configuration.md).

## Uploaded tile images from an older version

Older versions stored uploaded binder and deck images in `src/magic_collector/static/group_images/` and `static/deck_images/`. They now live in `UPLOAD_DIR` (default `instance/uploads/`). Run this once after upgrading:

```bash
uv run magic-collector move-uploads
```

Each image is checked and moved, and its binder or deck is updated. SVG images are no longer accepted, so a tile that used one loses its image (the old file stays where it was). Upload a JPEG, PNG, WebP or GIF instead.
