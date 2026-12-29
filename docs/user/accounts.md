# Accounts

How accounts, login and the local single-user mode work. The settings are in [configuration.md](configuration.md).

## Two modes

- **`AUTH_MODE=accounts`** (the default): people log in with a username and a password. Use this mode whenever other people can reach the app.
- **`AUTH_MODE=local-single-user`**: there is no login. Every request acts as one built-in user, `LOCAL_USERNAME` (default `local`), which the app creates on first use. The app refuses to start in this mode when `HOST` is not a loopback address (`127.0.0.1`, `::1`, `localhost`), because anyone who can reach the app would act as that user. `.env.example` uses this mode for a local setup.

## Creating an account

An administrator creates accounts on the command line:

```bash
uv run magic-collector create-user alice           # asks for the password twice
uv run magic-collector create-user bob --admin --email bob@example.com
echo 'a long password' | uv run magic-collector create-user carol --password-stdin
```

Usernames are 3 to 64 letters, digits, dots, dashes or underscores. Upper and lower case count as the same name. A password has at least 10 characters. Passwords are stored as argon2id hashes, never in plain text.

Visitors can create their own account on `/signup` only when `ALLOW_SIGNUP=true`. It is off by default.

## Signing in and out

- Log in on `/login`. When the username or the password is wrong, the message does not say which one. Login and sign-up posts are rate limited per client address (`RATE_LIMIT_LOGIN`, default 10 per minute).
- The sidebar shows your username. Click it to change your password, which needs the current password.
- Log out with the button below your username. On a phone, use **Log out** in the tab bar at the bottom. The session is cleared.
- If you forget a password, an administrator sets a new one: `uv run magic-collector set-password alice`.
- The built-in local user has no password. To log in as that user after a switch to `accounts` mode, give it one with `set-password` first.

## Data from before accounts

Upgrading a database from before accounts (`magic-collector db upgrade`) gives every collection row, binder, deck and setting to the first user. When there is no user yet, the upgrade creates the built-in `local` user for them. In `local-single-user` mode nothing changes for you. To use that data in `accounts` mode, give the local user a password (`magic-collector set-password local`) and log in as `local`. New accounts start with their own empty My Collection.

## What is private

Each user has their own collection, binders, decks and settings (theme and currency). Nobody else can see or change them: another user's binder or deck answers "not found". Uploaded tile images are served only to their owner. The card catalog is shared.

Card pages, set pages and search are public: anyone can use them without an account. Without an account they show nothing as owned, and an anonymous visitor's currency choice is kept in a cookie only. Everything else needs a login: the home page (anonymous visitors go to Sets), the collection, binders, decks, settings, uploads and the routes that fetch data from Scryfall. When you are not logged in, a private page sends you to the login page and back afterwards. A script call gets HTTP 401.
