# Remove Elasticsearch: the database is the only search store

Card search had two backends: Elasticsearch, and a SQL fallback used when Elasticsearch was missing. We removed Elasticsearch, so **the database is the only search store**. Spec decision D2: [spec](../../.scratch/restructure-and-harden/spec.md).

## Considered Options

- **Keep both backends behind an abstraction.** Rejected: the fallback already covered every filter, a second backend doubled the test surface, and the Elasticsearch setting `ELASTICSEARCH_VERIFY_CERTS=false` disabled TLS checks.
- **Keep Elasticsearch only.** Rejected: it forces everyone to run a separate server for a collection-sized catalog (tens of thousands of cards) that SQLite handles well.

## Consequences

- No search-backend abstraction exists. Search is one service over the database.
- If search needs more later, the next step is SQLite FTS5 (or PostgreSQL full-text search after a move) behind the same service function.
- The `elasticsearch` dependency and its settings are gone.
