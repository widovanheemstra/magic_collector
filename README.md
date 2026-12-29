# Magic: The Gathering Collector

A comprehensive Python web application for collecting and managing Magic: The Gathering cards using the Scryfall API. This application provides a complete solution for Magic: The Gathering enthusiasts to organize their collection, build decks, and explore card data.

## Features

### Core Functionality
- **Sets Management**: Browse all available Magic: The Gathering sets with details like release dates, card counts, and set types
- **Card Database**: View cards from specific sets with images, mana costs, types, oracle text, and comprehensive card details
- **Collection Management**: Track your personal card collection with foil/non-foil quantities and collection value
- **Deck Building**: Create and manage Magic decks with main deck and sideboard support
- **Advanced Search**: Search through cards by name, type, oracle text, and other attributes
- **Data Storage**: All data is stored locally in a SQLite database for offline access
- **API Integration**: Fetches data from the official Scryfall API with automatic updates

### Collection Features
- Add/remove cards from your personal collection
- Track both foil and non-foil quantities separately
- View collection value based on current market prices
- Update card prices and legalities from Scryfall API
- Collection statistics and overview

### Deck Building Features
- Create and manage multiple decks
- Support for main deck and sideboard
- Deck validation against your card database
- Collection quantity checking for deck cards
- Deck editing and deletion
- Format specification for each deck

### Search & Discovery
- Full-text search across card names, types, and oracle text
- Paginated search results
- Browse cards by set
- View detailed card information with images
- See other printings of the same card

## Installation

1. Clone or download this repository
2. Install [uv](https://docs.astral.sh/uv/) if you don't have it yet, then install the dependencies:
   ```bash
   uv sync
   ```
3. (Optional) Create a `.env` file to customize configuration (see [docs/user/configuration.md](docs/user/configuration.md))
4. Create or upgrade the database:
   ```bash
   uv run magic-collector db upgrade
   ```
   This also adopts a database from an older version. See [docs/user/installation.md](docs/user/installation.md).

## Configuration

Settings come from environment variables or a `.env` file (copy `.env.example`). Every setting, its default and its meaning is listed in [docs/user/configuration.md](docs/user/configuration.md). Without a `.env` file the defaults are used. Debug mode is refused unless `HOST` is a loopback address.

## Usage

1. Run the application:
   ```bash
   uv run magic-collector serve   # or `run` for the Flask development server
   ```

2. Open your web browser and navigate to `http://localhost:5001`

3. **Initial Setup**: Click "Fetch All Sets" to load all available Magic sets from the Scryfall API

4. **Browse Data**:
   - View all sets on the "All Sets" page
   - Click on any set to view its cards
   - Use "Fetch Cards" to load card data for specific sets

5. **Manage Collection**:
   - Add cards to your collection from card detail pages
   - View your collection with current values
   - Update card prices and legalities

6. **Build Decks**:
   - Create and manage multiple decks
   - Add main deck and sideboard cards
   - Check collection quantities for deck cards

7. **Search Cards**:
   - Use the search functionality to find specific cards
   - Search by name, type, or oracle text

## API Endpoints

### Main Pages
- `/` - Home page with database statistics and recent sets
- `/sets` - View all available sets
- `/cards/<set_code>` - View cards for a specific set
- `/card/<card_id>` - View detailed information for a specific card
- `/collection` - View and manage your personal card collection
- `/search` - Search cards by name, type, or oracle text
- `/decks` - View and manage your decks
- `/deck/<deck_id>` - View individual deck details
- `/deck/new` - Create a new deck
- `/deck/<deck_id>/edit` - Edit an existing deck
- `/settings` - Application settings and database management

### Data Management
- `/fetch_sets` (POST) - Fetch and store all sets from Scryfall API
- `/fetch_cards/<set_code>` (POST) - Fetch and store cards for a specific set
- `/refresh_card/<card_id>` - Refresh individual card data from Scryfall API

### Collection Management
- `/add_to_collection` (POST) - Add cards to your collection
- `/update_collection_quantity` (POST) - Update exact quantity of cards in collection
- `/clear_collection` (POST) - Clear all cards from collection
- `/update_collection_prices` (POST) - Update prices and legalities for all collection cards

### Deck Management
- `/add_deck` (POST) - Add a new deck
- `/update_deck` (POST) - Create or update a deck with validation
- `/delete_deck` (POST) - Delete a deck
- `/delete_all_decks` (POST) - Delete all decks

### API Data Endpoints
- `/get_sets` - Get all sets for dropdown menus
- `/get_set_info/<set_code>` - Get set information including max collector number
- `/get_database_stats` - Get comprehensive database statistics

## Database Schema

The application uses SQLite with the following tables:

### Core Tables
- **sets**: Stores set information (id, code, name, type, release date, card count, etc.)
- **cards**: Stores comprehensive card information (name, mana cost, type, rarity, oracle text, image URLs, prices, legalities, etc.)

### Single-pool collection schema
- **user_collection**: The single pool of owned cards — one row per card and finish (`card_id`, `quantity`, `is_foil`, timestamps). My Collection is the only place ownership quantities live.
- **collection_groups**: Binders (custom selections). My Collection is the default binder; set groups are no longer stored.
- **binder_cards**: Binder membership (`group_id`, `card_id`). A binder references pool cards and never owns copy quantities, so a card in several binders is counted once.
- **card_legalities_history**: Historical tracking of card legalities across formats
- **card_prices_history**: Historical tracking of card prices over time

### Deck Building
- **decks**: Stores deck information (name, description, format, timestamps)
- **deck_cards**: Links decks to cards with quantities and sideboard status

### Key Features
- Foreign key relationships maintain data integrity
- JSON storage for complex data (prices, legalities, image_uris, card_faces)
- Automatic timestamp tracking for all data
- Support for both foil and non-foil card variants
- Historical data tracking for prices and legalities

## Maintenance Scripts

**Back up the database before upgrading it.** `uv run magic-collector db upgrade` adopts an existing `magic_collector.db` without changing its data, but a copy costs nothing. See [docs/user/installation.md](docs/user/installation.md).

```bash
cp magic_collector.db magic_collector.db.bak
```

Load every set and card from Scryfall's bulk data file (one download; asks first, `-y` skips the question):

```bash
uv run magic-collector load-bulk
```

Backfill stored "A-" card names (Arena rebalanced cards such as `A-Sorin, Imperious Bloodlord`) from Scryfall by id through the normalized ingest path; when Scryfall no longer serves a card (404), the stored row is normalized in place with its data and images kept. Also normalizes legacy deck card names. Safe to run more than once:

```bash
uv run magic-collector backfill-a-prefix
```

## Data Sources

- [Scryfall API - Sets](https://scryfall.com/docs/api/sets/all)
- [Scryfall API - Cards](https://scryfall.com/docs/api/cards/collector)
- [Scryfall Bulk Data API](https://scryfall.com/docs/api/bulk-data)

All Scryfall requests go through `src/magic_collector/integrations/scryfall.py`. It sends `User-Agent: MagicCollector/<version>` and `Accept: application/json`, keeps to Scryfall's [rate limits](https://scryfall.com/docs/api/rate-limits) (at most 2 requests per second on search, named, random and collection), and backs off for at least 30 seconds on HTTP 429. If Scryfall keeps answering 429, the app shows a message and stops the batch. The old `SCRYFALL_USER_AGENT` setting is gone.

## Technologies Used

- **Backend**: Python Flask
- **Database**: SQLite
- **Frontend**: HTML, Bootstrap 5, Font Awesome
- **API**: Scryfall REST API
- **Data Format**: JSON

## Features in Detail

### Sets Information
- Set name, code, and type
- Release date and card count
- Block information and parent sets
- Digital/foil status
- Set icons and search URIs
- Printed size and card counts

### Cards Information
- Card name and mana cost
- Type line and oracle text
- Power and toughness
- Rarity and collector number
- Artist and border color
- Card images (normal, large, small)
- Current pricing (USD, EUR, TIX)
- Legalities across all formats
- Card faces for double-sided cards
- Color identity and mana symbols
- EDHREC and penny rankings

### Collection Management
- Track foil and non-foil quantities separately
- Real-time collection value calculation
- Add/remove cards with quantity controls
- Collection statistics and overview
- Price history tracking

### Deck Building
- Create unlimited decks with descriptions
- Main deck and sideboard support
- Deck validation against card database
- Collection quantity checking
- Format specification (Standard, Modern, etc.)
- Deck editing and management
- Card name validation

## Legal

Magic Collector is unofficial Fan Content permitted under the [Fan Content Policy](https://company.wizards.com/en/legal/fancontentpolicy). Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.

Card data and images provided by [Scryfall](https://scryfall.com). Prices are estimates; no guarantee.

## Notes

- The application fetches data from the Scryfall API on demand
- Data is cached locally in SQLite for faster access and offline use
- Card images are displayed when available from the API
- The application handles pagination for large sets automatically
- Deck building includes validation against your card database
- Historical data tracking for prices and legalities
- Support for double-sided cards and complex card types
- Real-time collection value calculation based on current market prices
