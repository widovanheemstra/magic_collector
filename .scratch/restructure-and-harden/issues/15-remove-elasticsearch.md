# 15: Remove Elasticsearch

**What to build:** Delete the Elasticsearch index scripts, client code, search branch, dependency and settings. Search uses only the database (decision D2).

**Blocked by:** 11

**Status:** ready-for-agent

**Requirements:** D2

## Acceptance criteria

- [ ] Deleted: `create_elk_index.py`, `load_bulk_cards_to_elk.py`, `es_search_backend()`, the ES branch in `run_card_search`, `_ES_STATE`
- [ ] `elasticsearch` removed from dependencies (`uv remove elasticsearch`); `ELASTICSEARCH_*` removed from `.env.example`, README, AGENTS.md, GLOSSARY.md, `Settings`
- [ ] Tests: port-1 setup removed from `conftest.py`; `test_bulk_elk_loader_prepares_normalized_names_and_faces` and ES-only parity tests removed; SQLite search tests unchanged and green
- [ ] `search_text.py` kept (used by the SQLite path)
- [ ] Ticket comment lists any search behaviour that only the ES path had (e.g. ranking, accent-insensitive matching) and whether the SQLite path covers it; gaps become new tickets
- [ ] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [ ] Docs affected by this ticket are updated in the same change (spec §Docs)
- [ ] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments

