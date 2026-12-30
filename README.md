# Magic Collector

A web app to collect, value, organise and build decks with Magic: The Gathering cards. Card data comes from [Scryfall](https://scryfall.com); the app keeps a local copy in SQLite and puts your own collection, binders and decks on top. It runs on your own computer, and works like an app on a phone.

## What it does

- **Sets and cards**: browse every set, its cards, prices and legalities; refresh data from Scryfall.
- **Collection**: one pool of owned cards with foil and non-foil quantities and a collection value in USD or EUR. Binders are hand-picked views over that pool, so a card is never counted twice. Split the pool by set, rarity, card type or colour identity, and browse or search every owned card on the My Collection page.
- **Decks**: a deck builder with main deck and sideboard, grouping by type, colour, mana value or name, a mana curve, format warnings and "what do I still need".
- **Search**: free text and structured filters (colours, rarity, mana value, price, abilities, owned only).
- **Selection mode**: pick cards on a set, search or My Collection page and add them to (or remove them from) the collection, a binder or a deck in one go.
- **Accounts**: each user has their own collection, binders, decks and settings. For use on your own computer there is a no-login single-user mode.

More in [docs/user/features.md](docs/user/features.md).

## Quick start

You need [uv](https://docs.astral.sh/uv/) (it installs the right Python for you).

```bash
git clone <this repository> && cd magic_collector
uv sync                                   # install the dependencies
cp .env.example .env                      # local single-user mode: no login
uv run magic-collector db upgrade         # create the database
uv run magic-collector serve              # start on http://127.0.0.1:5001
```

Open <http://127.0.0.1:5001>, go to **Sets** and click **Sync with Scryfall**, then open a set and fetch its cards. To load the whole catalog at once, run `uv run magic-collector load-bulk`.

Want logins (for example when other people use the app)? Leave `AUTH_MODE=accounts` (the default, without `.env`) and create a user first: `uv run magic-collector create-user <name> --admin`. See [docs/user/accounts.md](docs/user/accounts.md).

## Documentation

- For users: [installation and upgrading](docs/user/installation.md), [running locally](docs/user/running-locally.md), [configuration](docs/user/configuration.md), [accounts](docs/user/accounts.md), [features](docs/user/features.md), [hosting](docs/user/hosting.md), [troubleshooting](docs/user/troubleshooting.md), [changelog](CHANGELOG.md), [security](SECURITY.md).
- For developers: [CONTRIBUTING.md](CONTRIBUTING.md), [architecture](docs/dev/architecture.md), [adding a feature](docs/dev/adding-a-feature.md), [testing](docs/dev/testing.md), the other guides in [docs/dev/](docs/dev/), the decisions in [docs/adr/](docs/adr/) and the [glossary](GLOSSARY.md).

## Scryfall

All Scryfall requests go through one client (`src/magic_collector/integrations/scryfall.py`). It identifies the app (`User-Agent: MagicCollector/<version>`), keeps to Scryfall's [rate limits](https://scryfall.com/docs/api/rate-limits) and backs off for at least 30 seconds on HTTP 429. Prices are refreshed at most once a day per card, because Scryfall updates them once a day. The rules the app follows are in [docs/dev/compliance.md](docs/dev/compliance.md).

## Legal

Magic Collector is unofficial Fan Content permitted under the [Fan Content Policy](https://company.wizards.com/en/legal/fancontentpolicy). Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.

Card data and images provided by [Scryfall](https://scryfall.com). Prices are estimates; no guarantee.
