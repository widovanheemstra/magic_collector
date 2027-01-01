# Features

What the app can do, page by page.

Card, set and search pages are public. Everything else needs a login, unless the app runs in local single-user mode (see [accounts.md](accounts.md)).

## Sets and cards

- **Sets** lists every set with its release date, card count and how many of its cards you own. **Sync with Scryfall** (also in Settings) loads the list from Scryfall.
- A set page shows its cards; **Fetch cards** loads them from Scryfall. Sort by collector number, colour or rarity, or show only owned cards. **Add set to collection** adds one copy of every card you do not own yet.
- A card page shows the image, text, prices in both finishes, legalities, other printings and the decks that use it.
- Prices are in USD or EUR (the switch in the sidebar or in Settings).

## Collection and binders

- **My Collection** holds every copy you own, split into foil and non-foil. The collection page opens with boxes for your cards (total and unique), the collection value and the number of binders. Below them, the **Binders** section shows your most recent binders, two rows on a wide screen and three on a phone ("View all" shows the rest), a **New binder** button, a box to filter binders by name, and **Select**: pick binders, then **Delete N binders** removes them in one go (your cards stay in My Collection). The **By ⌄** table follows: choose the perspective in its heading. **Set** (the default) lists the sets you cover with how much of each you own; **Rarity** (basic lands count as their own Land tier), **Card type** (a card with several types counts in each) and **Color identity** (one row per exact color combination, e.g. Azorius) show unique cards, copies and value. Select a column heading (any but the icon) to sort: ascending, then descending, then back to the default order (most owned first for sets, the natural order otherwise). Select a row to open those cards in My Collection. Select the cards box to open **My Collection** (`/collection/owned`): every card you own in a grid, 60 per page, with the advanced search at the top, quantity steppers on each card (hover a card; they are off in selection mode) and selection mode.
- A **binder** is a hand-picked view over My Collection: adding a card to a binder does not add a copy. Removing the last copy of a card removes it from every binder too.
- **Add cards** (sidebar button) pastes a list of cards, previews the matches and adds them to a binder.
- **Update prices** refreshes the prices of the cards you own; cards refreshed in the last 24 hours are skipped.
- **Selection mode** on a set, search or My Collection page: pick cards, then add one non-foil copy of each to My Collection, **Remove from collection** one copy of each (non-foil first, else foil; the last copy takes the card out of its binders too), add them to a binder or a deck, **Delete from collection** every copy, or **Export** them as an Arena list.

### Tile images

A binder or deck tile can show:

- **a card's art**: pick a card in the image picker, or select **★** on a card's row in a saved deck's builder (point at the row to see its buttons). The tile shows its Scryfall art crop with the artist's name; in the builder, the ★ of the cover's card stays highlighted;
- **an upload**: a JPEG, PNG, WebP or GIF of at most 5 MB (SVG is not accepted). Only you see it. You can use one upload on several of your own binders and decks, but not another user's upload. When the last binder or deck that uses an upload is deleted or gets another image, the file is removed;
- **a URL**: only a Scryfall card image (`https://cards.scryfall.io/...`). Images from other sites are refused, because the app's security policy only loads images from this site and from Scryfall.

## Decks

- **Decks** lists your decks with their value, colours and how many cards you own.
- The deck builder edits a deck in place: search and add cards, change quantities, move cards between main deck and sideboard. Group the list by type, colour, mana value or name.
- The side panel shows the mana curve, the deck value, and warnings for the chosen format (deck size, banned cards, the commander and its colour identity). Warnings never block saving.
- On a wide window (at least 1024 × 600 pixels) the builder fits the window: the search panel, the deck list and the side panel each scroll on their own, and the **Main** / **Sideboard** tabs stay at the top of the list. On a smaller window the page scrolls and the tabs stick to the top; the deck's main card and its stats come right under the list, with the search below them. The preview shows the card under the pointer only on a wide window with a mouse; otherwise it shows the deck's main card.
- **Commander.** In Commander, Pauper Commander, PreDH, Duel Commander, Brawl and Standard Brawl, choose the commander with the shield button on its row in the main deck (hover the row). A deck has one commander, or two for partners or a commander with a background. The commander goes to a **Commander** group at the top of the list and counts toward the 100 cards. The colour identity check uses it: every other main-deck card must fit within the commander's colour identity (of both commanders together for a pair). Without a commander the deck shows "No commander chosen", and a card that cannot be a commander is reported: in Commander a legendary creature (or a card that says it can be your commander; in Brawl also a legendary planeswalker), in Pauper Commander a creature with an uncommon printing in your card database. Moving the commander to the sideboard or removing it clears the mark. In another format the mark is kept but has no effect.
- **Add to collection** makes My Collection hold the deck's cards (in a "Deck: <name>" binder) without counting cards you already own twice.
- **Make a deck** on a binder page creates a deck from that binder's cards.
- Paste a decklist (`4 Lightning Bolt`) to create a deck; unknown names are looked up on Scryfall, and names it does not know are reported. Lines starting with `//` (as in an exported list) and a set code with a collector number after the name (`4 Lightning Bolt (M10) 146`) are ignored. Section headers (`Commander`, `Deck`, `Main deck`, `Mainboard`, `Sideboard`, with or without `//`, a colon or a count) are never read as cards. The cards under a `Commander` header become the commanders; without that header, in a commander format, the first card of the main deck becomes the commander when it can be one. **Export list** writes the commanders under `// Commander`, so an exported list pastes back with the same commander.

## Search

**Advanced search** looks through the local card database: free text over name, type and rules text, and filters for name, type, colours (**Exact**: the card has exactly the selected colours; **Any**: its colours fit within the selection, as for a Commander deck), rarity, set, mana value, price, abilities and "owned only" (needs a login). Results are paged. Quick find (⌘K / Ctrl+K in the sidebar) jumps to a card by name.

## Settings

Choose the theme (light, dark, or follow the system) and the display currency, and see database statistics. Your settings are your own; they do not change other users' settings.

## On a phone

The pages work down to 360 px wide. On a phone the sidebar becomes a tab bar at the bottom, the footer sits directly above the tab bar, the card details (set, release date, rarity and so on) become a list, wide tables scroll sideways, and buttons are at least 44 px high on touch screens. The card preview that appears on hover on a computer is not shown on a touch screen: tap a card to open its page.

### Install the app

You can install Magic Collector so that it opens like an app, without the browser bars. Browsers allow this only on HTTPS or on `localhost`.

- **Android (Chrome):** open the site, open the ⋮ menu and choose **Install app** (or **Add to Home screen**).
- **iPhone and iPad (Safari):** open the site, tap the Share button and choose **Add to Home Screen**.
- **Computer (Chrome or Edge):** click the install icon at the right of the address bar.

The installed app keeps only its own files (styles, scripts, icons) for offline use. It never stores your collection, decks or other pages. Without a network you see a "You are offline" page; your cards come back when the connection does.
