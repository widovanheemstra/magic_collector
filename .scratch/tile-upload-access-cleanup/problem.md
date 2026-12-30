## Omschrijving
Los twee problemen met eigen uploads van tegelafbeeldingen op (decks en binders) in magic_collector.
Lees eerst AGENTS.md, docs/dev/security.md (Uploads en Ownership) en docs/dev/testing.md.
Werk in een eigen branch of worktree en raak niet-gecommit werk van anderen niet aan.

## Probleem 1: een upload van een ander is op te vragen
- check_tile_image_url (src/magic_collector/schemas/requests.py) accepteert elk lokaal pad.
  Gebruiker B kan de /uploads/...-URL van gebruiker A als tegel-URL opslaan, waarna
  owner_uses_image (repositories/tile_images.py) het bestand aan B serveert.
- Gewenst: een /uploads/...-URL wordt alleen geaccepteerd als een deck of binder van
  dezelfde gebruiker die URL al gebruikt. Anders een veldfout, die niet verraadt of het
  bestand bestaat.
- De controle hoort in de service-laag, niet in het Pydantic-schema: daar is de eigenaar
  en de database niet bekend.
- Een bewerkformulier dat de huidige upload-URL opnieuw meestuurt moet blijven werken.

## Probleem 2: oude bestanden blijven op schijf staan
- delete_image (storage/uploads.py) wordt nergens aangeroepen.
- Gewenst: verwijder het bestand nadat de databasewijziging is gecommit, bij het
  verwijderen van een deck of binder en bij het vervangen van een upload door een URL of
  een gekozen kaart.
- Verwijder geen bestand dat een andere rij nog gebruikt. Let ook op save_image: die wist
  bij een nieuwe upload alle eerdere bestanden van hetzelfde deck of dezelfde binder.
- Een mislukte databasewijziging mag geen bestand verwijderen.

## Werkwijze
- Schrijf eerst tests in tests/web/ die beide problemen aantonen en nu falen. Deze analyse
  komt uit het lezen van de code en is nog niet getest; meld het als een probleem niet
  blijkt te bestaan.
- Houd de lagen aan: blueprint -> service -> repository; bestanden alleen via
  storage/uploads.py.
- Werk docs/dev/security.md bij.

## Klaar wanneer
- uv run pytest --cov, uv run ruff check . en uv run mypy slagen, ook de strict-run uit
  AGENTS.md.
- Je meldt wat er is gewijzigd en wat er niet is gecontroleerd.

Niet doen: bestaande wees-bestanden opruimen, het databaseschema wijzigen, committen of
pushen zonder toestemming.
