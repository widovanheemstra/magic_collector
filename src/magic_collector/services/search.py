"""Card search: the ``/search`` page, the deck builder's advanced search and the card picker."""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from magic_collector.domain.card_images import card_image_uris
from magic_collector.domain.card_names import normalize_card_name
from magic_collector.repositories import search as repo
from magic_collector.schemas.requests import SEARCH_PAGE_SIZE, CardPickerQuery, SearchQuery
from magic_collector.schemas.responses import (
    CardPickerResponse,
    DeckSearchResponse,
    DeckSearchResult,
    PickerResult,
)
from magic_collector.services.card_views import card_view
from magic_collector.services.pricing import price_with_fallback

PICKER_MIN_CHARS = 2
PICKER_CANDIDATES = 60
PICKER_RESULTS = 15
_ENGINE_LABELS = {"sqlite": "SQLite", "postgresql": "PostgreSQL"}


@dataclass
class SearchResults:
    """One page of search results and the paging facts around it."""

    query: SearchQuery
    results: list[dict[str, Any]]
    total_results: int
    page: int
    per_page: int
    total_pages: int
    engine: str
    filters_qs: Callable[..., str]


def _engine_label(session: Session) -> str:
    name = session.get_bind().dialect.name
    return _ENGINE_LABELS.get(name, name)


def _filters_qs(query: SearchQuery) -> Callable[..., str]:
    """A function building the query string that keeps every filter (for paging links)."""

    def build(**overrides: str | None) -> str:
        base: dict[str, str] = {}
        if query.card_name:
            base["name"] = query.card_name
        if query.card_text:
            base["text"] = query.card_text
        if query.card_type:
            base["type"] = query.card_type
        if query.abilities:
            base["abilities"] = query.abilities
        base.update(
            {
                "q": query.q,
                "set": ",".join(query.sets),
                "rarity": ",".join(query.rarities),
                "colors": ",".join(query.colors),
                "cmc": query.cmc_raw,
                "price_min": query.price_min_raw,
                "price_max": query.price_max_raw,
                "owned": "1" if query.owned else "",
            }
        )
        if query.color_mode != "exact":
            base["color_mode"] = query.color_mode
        base.update({k: v for k, v in overrides.items() if v is not None})
        return urlencode({k: v for k, v in base.items() if v})

    return build


def run_search(
    session: Session,
    query: SearchQuery,
    currency: str,
    *,
    per_page: int = SEARCH_PAGE_SIZE,
    owner: int | None = None,
) -> SearchResults:
    """Run a search; the requested page is clamped to the last page."""
    price_key = "eur" if currency == "EUR" else "usd"
    page = repo.search_cards(
        session, query, price_key=price_key, page=query.page, per_page=per_page, owner=owner
    )
    total_pages = max(1, (page.total + per_page - 1) // per_page)
    current = min(query.page, total_pages)
    if current != query.page:  # the page asked for is past the end: show the last one
        page = repo.search_cards(
            session, query, price_key=price_key, page=current, per_page=per_page, owner=owner
        )
    return SearchResults(
        query=query,
        results=[card_view(session, card, nf, f, currency) for card, nf, f in page.rows],
        total_results=page.total,
        page=current,
        per_page=per_page,
        total_pages=total_pages,
        engine=_engine_label(session),
        filters_qs=_filters_qs(query),
    )


def _set_tag_label(name: str) -> str:
    return name if len(name) <= 12 else name[:12] + ".."


def search_page(
    session: Session, query: SearchQuery, currency: str, *, owner: int | None = None
) -> dict[str, Any]:
    """Template context of ``/search``."""
    res = run_search(session, query, currency, owner=owner)
    picker_sets = [
        {"code": code, "name": name, "owned": owned}
        for code, name, owned in repo.set_picker_rows(session, owner=owner)
    ]
    names = {s["code"]: s["name"] for s in picker_sets}
    all_sets = [s for s in picker_sets if s["owned"]] if query.owned else picker_sets

    # Selected sets render as tags above the filter input: long names are
    # shortened, and a trailing ".." tag signals that more are selected.
    tags = [
        {
            "code": code,
            "name": str(names.get(code, code)),
            "label": _set_tag_label(str(names.get(code, code))),
        }
        for code in query.sets
    ]
    # Selection scope: a stable key per filter combination (page excluded), so
    # a selection survives paging but a new search starts fresh.
    scope = "search-" + hashlib.sha1(res.filters_qs().encode("utf-8")).hexdigest()[:12]  # noqa: S324
    return {
        "query": query.q,
        "results": res.results,
        "total_results": res.total_results,
        "selection_scope": scope,
        "page": res.page,
        "per_page": res.per_page,
        "total_pages": res.total_pages,
        "engine": res.engine,
        "all_sets": all_sets,
        "filters": res.filters_qs,
        "selected_sets": query.sets,
        "selected_set_tags": tags[:4],
        "selected_tags_overflow": len(tags) > 4,
        "selected_rarities": query.rarities,
        "selected_colors": query.colors,
        "color_mode": query.color_mode,
        "card_name": query.card_name,
        "card_text": query.card_text,
        "card_type": query.card_type,
        "abilities": query.abilities,
        "cmc": query.cmc_raw,
        "price_min": query.price_min_raw,
        "price_max": query.price_max_raw,
        "owned": query.owned,
    }


def _first_image(view: dict[str, Any]) -> str | None:
    images = view.get("image_uris")
    if isinstance(images, dict) and (images.get("small") or images.get("normal")):
        return images.get("small") or images.get("normal")
    for face in view.get("card_faces") or []:
        face_images = (face or {}).get("image_uris") or {}
        found = face_images.get("small") or face_images.get("normal")
        if found:
            return str(found)
    return None


def deck_search(
    session: Session, query: SearchQuery, currency: str, *, owner: int | None = None
) -> DeckSearchResponse:
    """Advanced-search results for the deck builder's search panel."""
    res = run_search(session, query, currency, owner=owner)
    keywords = repo.keywords_by_card(session, [r["id"] for r in res.results])
    results = [
        DeckSearchResult(
            id=r["id"],
            name=r["name"] or "",
            mana_cost=r["mana_cost"] or "",
            type_line=r["type_line"] or "",
            oracle_text=r["oracle_text"] or "",
            abilities=keywords.get(r["id"], []),
            own=(r["qty_regular"] or 0) + (r["qty_foil"] or 0),
            price=r["price"],
            image=_first_image(r),
        )
        for r in res.results
    ]
    return DeckSearchResponse(results=results, total_results=res.total_results, engine=res.engine)


def card_picker(
    session: Session, query: CardPickerQuery, currency: str, *, owner: int | None = None
) -> CardPickerResponse:
    """Up to 15 cards matching the typed text, for the deck add panel and tile picker."""
    text = normalize_card_name(query.q) or ""
    if len(text) < PICKER_MIN_CHARS:
        return CardPickerResponse(results=[])
    results: list[PickerResult] = []
    for card, own in repo.picker_matches(session, text, PICKER_CANDIDATES, owner=owner):
        if query.scope == "owned_only" and own == 0:
            continue
        images = card_image_uris(card.image_uris or None, card.card_faces or None)
        results.append(
            PickerResult(
                name=card.name,
                mana_cost=card.mana_cost or "",
                type_line=card.type_line or "",
                own=own,
                price=price_with_fallback(session, card.name, card.prices, False, currency),
                image=images.get("small") or images.get("normal"),
                art_crop=images.get("art_crop"),
            )
        )
    if query.scope == "owned_first":
        results.sort(key=lambda r: (r.own == 0, (r.name or "").lower()))
    return CardPickerResponse(results=results[:PICKER_RESULTS])
