# Scryfall

All Scryfall traffic goes through `src/magic_collector/integrations/scryfall.py` (rule C1). A test fails if another file names `api.scryfall.com`.

## Layers

| Layer | Module | Job |
|---|---|---|
| Client | `integrations/scryfall.py` | `request()` sends the headers, spaces calls, backs off on HTTP 429. The typed functions below build on it. |
| Payloads | `schemas/scryfall.py` | Pydantic models `ScryfallSet`, `ScryfallCard` (with `card_faces`, `image_uris`, `prices`, `legalities`), `BulkDataInfo`. `extra="allow"`: new Scryfall fields pass through. |
| Storage | `services/catalog_sync.py` | The one implementation that writes sets and cards. Used by the web routes and the CLI. |

Typed functions: `get_sets()`, `get_set_cards(code)`, `get_card(id)` (None on 404), `get_cards_collection(identifiers)`, `get_bulk_data_info()`, `download_bulk_file(info)`. They raise `ScryfallError` subclasses: `ScryfallRateLimited`, `ScryfallNetworkError`, `ScryfallHTTPError`, and `ScryfallPayloadError` when a body does not match the models (the message names the field).

`ScryfallCard.as_record()` returns the payload as the dict `upsert_card` stores. It keeps only the fields Scryfall sent.

## Limits

| Endpoint | Minimum gap |
|---|---|
| `/cards/search`, `/cards/named`, `/cards/random`, `/cards/collection` | 500 ms |
| `/cards/manifest` | 6 s |
| everything else | 100 ms |

On HTTP 429 the client waits at least 30 s (or `Retry-After`) and retries twice, then raises `ScryfallRateLimited`. Prices refresh at most once per 24 h per card (`price_freshness.py`).

## Bulk data or the API

Use the API for a handful of cards: one set, one card, a pasted decklist (75 names per `/cards/collection` call). Use bulk data for anything large (rule C6):

```bash
uv run magic-collector load-bulk      # asks first; -y skips the question
```

`load-bulk` loads every set with `GET /sets`, reads `GET /bulk-data`, downloads the `default_cards` file once and stores each card through `upsert_card`. It never fetches single cards. Invalid cards in the file are skipped and counted.

`uv run magic-collector backfill-a-prefix` normalizes stored "A-" Arena card names (safe to repeat).

## Testing

Fake the HTTP transport, never the module functions: the `scryfall` fixture in `tests/conftest.py` patches `requests.request` and answers `/sets`, `/cards/search`, `/cards/<id>`, `/cards/collection` and `/bulk-data` from the payloads a test sets.
