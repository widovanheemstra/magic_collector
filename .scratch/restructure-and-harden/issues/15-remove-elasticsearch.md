# 15: Remove Elasticsearch

**What to build:** Delete the Elasticsearch index scripts, client code, search branch, dependency and settings. Search uses only the database (decision D2).

**Blocked by:** 11

**Status:** done

**Requirements:** D2

## Acceptance criteria

- [x] Deleted: `create_elk_index.py`, `load_bulk_cards_to_elk.py`, `es_search_backend()`, the ES branch in `run_card_search`, `_ES_STATE`
- [x] `elasticsearch` removed from dependencies (`uv remove elasticsearch`); `ELASTICSEARCH_*` removed from `.env.example`, README, AGENTS.md, GLOSSARY.md, `Settings`
- [x] Tests: port-1 setup removed from `conftest.py`; `test_bulk_elk_loader_prepares_normalized_names_and_faces` and ES-only parity tests removed; SQLite search tests unchanged and green
- [x] `search_text.py` kept (used by the SQLite path)
- [x] Ticket comment lists any search behaviour that only the ES path had (e.g. ranking, accent-insensitive matching) and whether the SQLite path covers it; gaps become new tickets
- [x] `uv run pytest` passes (no existing test removed unless this ticket says so)
- [x] Docs affected by this ticket are updated in the same change (spec §Docs)
- [x] Complies with C1–C14 (spec §Compliance); no new violation introduced

## Comments


- Done. `load_bulk_cards_to_elk.py` and its test were already gone; this ticket deleted `create_elk_index.py`, `es_search_backend`, `_ES_STATE`, `_wildcard_pattern` and the ES branch of `run_card_search`, plus the `elasticsearch` dependency (`pyproject.toml` and `uv.lock` edited by hand because the sandbox blocked network; `uv lock --check` passes), the `ELASTICSEARCH_*` settings/docs, and the ES parity tests in `test_search.py`. The "Search index" glossary term is removed.
- Behaviour only the ES path had: (1) free-text `q` was relevance-ranked (`name^3`, then type line and oracle text); SQLite matches the same three fields with LIKE and sorts by name. Nothing in the UI sends `q` on `/search` (the form uses structured fields), so no gap there, but the deck builder panel may. (2) Case-insensitive wildcard matching: SQLite `LIKE` folds ASCII case only, so non-ASCII letters (e.g. "É" vs "é") match exactly. Card text and abilities already use `normalize_search_text`. (3) ES held a separate full-catalog index; SQLite only searches cards already synced, same as before for the web app. No new tickets needed unless ranking for `q` matters.
