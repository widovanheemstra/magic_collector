# Magic Collector

A local web app for collecting, valuing, organizing, and deck-building Magic: The Gathering cards. Scryfall is the card data source; the app mirrors that catalog and layers your personal collection and decks on top.

## Language

### Catalog

**Card**:
One printing of a card name from a specific set — the unit you own and value. Many cards share a name.
_Avoid_: printing (the code's synonym — standardize on "card"), card name

**Card name**:
The shared face of a card, e.g. "Lightning Bolt". Decklists and search reference names, not cards.
_Avoid_: card, face

**Paper twin**:
The non-Arena card sharing a normalized name with an Arena "A-" card; it supplies the price when the Arena card's own prices are null. Called its twin in code.
_Avoid_: alternate, reprint

**Set**:
A release of cards (e.g. "9th Edition") with a set code, a block, and a release date.
_Avoid_: expansion, product

**Rarity**:
A card's scarcity tier within its set: common, uncommon, rare, or mythic (Scryfall also has special and bonus). In the rarity perspective, basic lands are counted as their own *Land* tier instead of common.
_Avoid_: tier, level

**Collector number**:
A card's position within its set; the default ordering of a collection.
_Avoid_: slot, position

**Color identity**:
The colors of every mana symbol in a card's cost and rules text, plus its color indicator. Used to group cards by color, and in Commander-style formats a deck may only contain cards within its commander's color identity.
_Avoid_: colors

**Mana cost**:
The symbols a card must pay to cast, from which its color identity and level are derived.
_Avoid_: cost, casting cost

**Double-faced card**:
A card with distinct front and back faces (e.g. split, morph) rather than a single face.
_Avoid_: split card, flip card

**Format**:
A game ruleset a card can be legal in, e.g. Standard, Modern, Commander.
_Avoid_: edition, constructible

**Legality**:
Whether a card is allowed in a format — Legal, Banned, or Restricted.
_Avoid_: status

### Your collection

**User**:
A person with an account: a username and (except for the built-in local user) a password. Each user has their own collection, binders, decks and settings; the catalog is shared.
_Avoid_: account holder, member, player

**Owner**:
The user a collection row, binder, deck or setting belongs to (`owner_id`). Only the owner can see or change it; for anyone else it does not exist (404).
_Avoid_: creator, author

**Local user**:
The built-in user of local single-user mode (`LOCAL_USERNAME`, default "local"), and the owner of data from before accounts. It has no password until one is set.
_Avoid_: default user, guest

**Collection**:
The cards you own, recorded as foil and non-foil quantities in a single pool.
_Avoid_: inventory, holdings

**Perspective**:
The dimension the Collection page splits your pool by: set (the default), rarity, card type, or color identity. Chosen from the "By …" heading.
_Avoid_: filter, view, grouping

**Sets covered**:
The sets represented in your pool: the set perspective of the Collection page.
_Avoid_: set group, set bucket

**Binder**:
A hand-picked selection of cards from the pool, given a name. Binder contents reference My Collection — cards are never copied, so nothing is counted twice.
_Avoid_: folder, list, copy, group

**My Collection**:
The single pool of every card you own — the only place ownership and quantities are recorded. Binders and set lists reference it. Created automatically and not deletable.
_Avoid_: default collection, home

**Foil**:
A card's foil finish — a variant tracked separately from non-foil.
_Avoid_: shiny, holo

**Non-foil**:
The standard finish of a card, tracked separately from foil.
_Avoid_: regular, base

**Deck**:
A named, formatted list of cards with a main section and an optional sideboard.
_Avoid_: build

**Sideboard**:
The optional section of a deck holding alternate cards, separate from the main deck.
_Avoid_: bench, subs

**Commander**:
The card (or pair of cards) a Commander-style deck is built around, chosen by the user and part of the main deck. It sets the deck's color identity. In Commander it is a legendary creature; in Pauper Commander an uncommon creature.
_Avoid_: general, leader

### Value

**Price**:
A card's market value in one currency (USD or EUR), with a foil and a non-foil figure.
_Avoid_: cost

**Collection value**:
The sum of each owned card's price multiplied by its quantity, shown in the display currency.
_Avoid_: total, portfolio

**Display currency**:
The currency — USD or EUR — you chose to show values in.
_Avoid_: locale

**Fresh prices**:
A card's prices when they were refreshed less than 24 hours ago (`prices_updated_at`). Scryfall updates prices once a day, so fresh prices are never refreshed again; older or never-refreshed prices are stale. A user cannot force an earlier refresh.
_Avoid_: cached prices, up-to-date prices

**Price history**:
The record of a card's prices across refreshes.
_Avoid_: price log

**Legality history**:
The record of a card's legality per format across refreshes.
_Avoid_: legality log

### Data sources

**Scryfall**:
The upstream catalog and API the app mirrors for card data, images, prices, and legalities.
_Avoid_: API

**Bulk data**:
Scryfall's full card dataset, pulled by the bulk loader script rather than the web app.
_Avoid_: dump, snapshot
