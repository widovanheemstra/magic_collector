import hashlib
import logging
import re
import sqlite3
from urllib.parse import urlencode

from flask import (
    Response,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)

from magic_collector import db
from magic_collector.db import get_raw_connection
from magic_collector.domain.card_images import (
    card_id_from_image_url,
    card_image_uris,
    is_full_card_image,
)
from magic_collector.domain.card_names import normalize_card_name
from magic_collector.domain.deck_rules import (
    DECK_GROUP_LABELS,
    DECK_GROUP_MODES,
    build_card_info,
    build_deck_rows,
    color_letters_from_identities,
    deck_curve,
    deck_value,
    deck_warnings,
    format_display_name,
    group_deck_rows,
    merge_deck_entries,
    order_formats,
)
from magic_collector.domain.decklist import parse_decklist_text
from magic_collector.domain.jsonfields import parse_json_or_none
from magic_collector.domain.mana import (
    COLOR_ORDER,
    VALID_COLOR_CODES,
    split_mana_cost,
    symbol_code,
)
from magic_collector.domain.pricing import (
    line_total,
    price_from_twins,
    resolve_card_price,
)
from magic_collector.domain.search_text import normalize_search_text
from magic_collector.domain.sorting import RARITY_ORDER
from magic_collector.integrations.scryfall import ScryfallRateLimited
from magic_collector.repositories import cards as cards_repo
from magic_collector.repositories import collection as collection_repo
from magic_collector.services import catalog_sync, collection
from magic_collector.web.blueprints import settings as settings_blueprint
from magic_collector.web.uploads import save_deck_image

logger = logging.getLogger(__name__)


class RouteRegistry:
    """Collects the decorators of this module so ``create_app`` can install them.

    Temporary: tickets 17-21 replace it with real blueprints per surface.
    Endpoint names stay exactly what ``@app.route`` gave them.
    """

    def __init__(self):
        self._calls = []

    def _record(self, method):
        def decorator_factory(*args, **kwargs):
            def decorator(func):
                self._calls.append((method, args, kwargs, func))
                return func

            return decorator

        return decorator_factory

    def context_processor(self, func):
        # Used bare (``@routes.context_processor``), unlike the others.
        self._calls.append(("context_processor", (), {}, func))
        return func

    def __getattr__(self, name):
        if name in ("route", "template_filter", "errorhandler"):
            return self._record(name)
        raise AttributeError(name)

    def install(self, flask_app):
        for method, args, kwargs, func in self._calls:
            if method == "context_processor":
                flask_app.context_processor(func)
            else:
                getattr(flask_app, method)(*args, **kwargs)(func)


routes = RouteRegistry()

# Set by configure() from Settings when the app is created.
SETTINGS = None
DATABASE = None


def configure(settings):
    """Point this module at the configured database (replaced by ticket 12)."""
    global SETTINGS, DATABASE
    SETTINGS = settings
    DATABASE = settings.database_path


def get_currency():
    """Display currency (the settings surface owns the rule; other surfaces still call this)."""
    return settings_blueprint.current_currency()


# Top-level destination for each route, used to highlight the sidebar/tab bar.
NAV_ACTIVE_BY_ENDPOINT = {
    "catalog.index": "home",
    "collection.view_collection": "collection",
    "collection.view_collection_group": "collection",
    "decks": "decks",
    "deck_view": "deck_builder",
    "deck_edit": "deck_builder",
    "deck_new": "deck_builder",
    "catalog.view_sets": "sets",
    "catalog.view_cards_by_set": "sets",
    "search_cards": "search",
    "settings.view_settings": "settings",
}


def get_sidebar_context():
    """Navigation data for the shell: binders with counts, the pool and deck totals, and the
    top-level destination to highlight. Consumed by _sidebar.html / _tabbar.html."""
    context = collection.sidebar_context(db.get_session())
    context["nav_active"] = NAV_ACTIVE_BY_ENDPOINT.get(request.endpoint, "")
    return context


@routes.context_processor
def inject_navigation():
    return get_sidebar_context()


# Custom Jinja2 filters
routes.template_filter("full_card_image")(is_full_card_image)


@routes.template_filter("strftime")
def strftime_filter(timestamp, format_string="%Y-%m-%d %H:%M"):
    """Format timestamp string"""
    if timestamp:
        try:
            from datetime import datetime

            # Handle both string and datetime objects
            if isinstance(timestamp, str):
                dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            else:
                dt = timestamp
            return dt.strftime(format_string)
        except (ValueError, AttributeError):
            return str(timestamp)
    return "N/A"


def _like_pattern(text):
    """Wrap text in %...% for LIKE, escaping backslash, % and _ wildcards."""
    escaped = str(text).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _color_filter_parts(colors, color_mode):
    """Describe a color-identity filter as (included, excluded, colorless_only).

    exact mode is AND: every selected WUBRG color must be in the identity, and
    selecting C adds the requirement that the identity is empty. Commander mode
    is subset: every color NOT selected is excluded, so colorless cards (empty
    identity) fit any selection.
    """
    wubrg_colors = [color for color in colors if color != "C"]
    if color_mode == "commander":
        return [], [color for color in COLOR_ORDER if color not in wubrg_colors], False
    return wubrg_colors, [], "C" in colors


@routes.template_filter("mana_symbols")
def mana_symbols_filter(mana_cost):
    """Render '{W}{U}{2}' as Scryfall mana-symbol SVGs (hybrid '{W/U}' -> 'WU')."""
    from markupsafe import Markup

    if not mana_cost:
        return Markup("")
    out = []
    for kind, part in split_mana_cost(mana_cost):
        if kind == "text":
            out.append(Markup.escape(part))
        else:
            sym = symbol_code(part)
            url = f"https://svgs.scryfall.io/card-symbols/{sym}.svg"
            alt_text = "{" + part + "}"
            out.append(
                Markup(
                    f'<img src="{url}" alt="{alt_text}" class="mc-mana" loading="lazy" '
                    f'width="20" height="20">'
                )
            )
    return Markup("").join(out) if out else Markup("")


def card_dict_from_row(row, qty_regular=0, qty_foil=0, currency="USD", *, cursor):
    """Turn a cards-table tuple (c.*) into a dict for the collection views,
    with resolved images, faces and prices for both finishes (with twin fallback)."""
    image_uris = parse_json_or_none(row[37])
    card_faces = parse_json_or_none(row[38])
    price = price_with_fallback(cursor, row[1], row[34], False, currency)
    price_foil = price_with_fallback(cursor, row[1], row[34], True, currency)
    return {
        "id": row[0],
        "name": row[1],
        "mana_cost": row[2],
        "cmc": row[3],
        "type_line": row[4],
        "oracle_text": row[5],
        "power": row[6],
        "toughness": row[7],
        "colors": row[8],
        "color_identity": row[9],
        "legalities": row[10],
        "set_code": row[21],
        "set_name": row[22],
        "collector_number": row[23],
        "rarity": row[24],
        "artist": row[25],
        "image_uris": image_uris,
        "card_faces": card_faces,
        "qty_regular": qty_regular,
        "qty_foil": qty_foil,
        "price": price,
        "price_foil": price_foil,
        "line_total": line_total(price, qty_regular, price_foil, qty_foil),
    }


def price_with_fallback(cursor, card_name, prices_json, is_foil=False, currency="USD"):
    """Resolve a card's price; when its own prices are null, use the
    normalized twin's (another card with the same normalized name that has a price)."""
    price = resolve_card_price(prices_json, None, is_foil, currency)
    normalized_name = normalize_card_name(card_name) if card_name else None
    if price is not None or not normalized_name:
        return price
    cursor.execute(
        """
        SELECT prices FROM cards
        WHERE name = ? AND prices IS NOT NULL AND prices != ''
        ORDER BY (image_uris IS NULL OR image_uris = ''), created_at DESC
    """,
        (normalized_name,),
    )
    twin_prices = [row[0] for row in cursor.fetchall()]
    return price_from_twins(prices_json, twin_prices, is_foil, currency)


@routes.route("/favicon.ico")
def favicon():
    """Serve the favicon for browsers that request it at the site root."""
    return current_app.send_static_file("favicon.ico")


def set_tile_image(cursor, table, row_id, image_url):
    """Store a deck/binder tile image and the card it came from (None for non-card URLs)."""
    assert table in ("decks", "collection_groups")
    cursor.execute(
        f"UPDATE {table} SET image_url = ?, image_card_id = ? WHERE id = ?",
        (image_url, card_id_from_image_url(image_url), row_id),
    )


def run_card_search(args, per_page=60):
    """Run the advanced card search for a request-args-like mapping.

    Returns the parsed filters, results and paging info shared by the /search
    page and the deck builder's advanced-search panel.
    """
    query = args.get("q", "").strip()
    card_name = (args.get("card_name") or args.get("name") or "").strip()
    card_text = (args.get("text") or "").strip()
    card_type = (args.get("type") or "").strip()
    abilities = (args.get("abilities") or "").strip()

    sets = []
    for raw in args.getlist("set"):
        for token in re.split(r"[,\s]+", raw.strip().lower()):
            if token and token not in sets:
                sets.append(token)

    rarities = []
    for raw in args.getlist("rarity"):
        for token in re.split(r"[,\s]+", raw.strip().lower()):
            if token in RARITY_ORDER and token not in rarities:
                rarities.append(token)
    cmc_raw = (args.get("cmc") or "").strip()
    price_min_raw = (args.get("price_min") or "").strip()
    price_max_raw = (args.get("price_max") or "").strip()
    owned = args.get("owned") == "1"

    color_mode = (args.get("color_mode") or "exact").strip().lower()
    if color_mode in ("commander", "any"):
        color_mode = "commander"
    elif color_mode != "exact":
        color_mode = "exact"

    raw_colors = args.getlist("colors")
    if not raw_colors and args.get("colors"):
        raw_colors = args["colors"].replace(",", " ").split()
    colors = []
    for raw in raw_colors:
        for token in re.split(r"[,\s]+", raw.strip()):
            code = token.upper()
            if code == "COLORLESS":
                code = "C"
            if code in VALID_COLOR_CODES and code not in colors:
                colors.append(code)

    page = max(1, args.get("page", 1, type=int))
    per_page = 60

    try:
        cmc = float(cmc_raw) if cmc_raw else None
    except ValueError:
        cmc = None
    try:
        price_min = float(price_min_raw) if price_min_raw else None
    except ValueError:
        price_min = None
    try:
        price_max = float(price_max_raw) if price_max_raw else None
    except ValueError:
        price_max = None

    currency = get_currency()
    price_key = "eur" if currency == "EUR" else "usd"

    # Keep filter state for pagination links.
    def filters_qs(**overrides):
        base = {}
        if card_name:
            base["name"] = card_name
        if card_text:
            base["text"] = card_text
        if card_type:
            base["type"] = card_type
        if abilities:
            base["abilities"] = abilities
        base.update(
            {
                "q": query,
                "set": ",".join(sets),
                "rarity": ",".join(rarities),
                "colors": ",".join(colors),
                "cmc": cmc_raw,
                "price_min": price_min_raw,
                "price_max": price_max_raw,
                "owned": "1" if owned else "",
            }
        )
        if color_mode != "exact":
            base["color_mode"] = color_mode
        base.update({k: v for k, v in overrides.items() if v is not None})
        return urlencode({k: v for k, v in base.items() if v not in (None, "")})

    results = []
    total_results = 0
    engine = "SQLite"

    included_colors, excluded_colors, require_colorless = _color_filter_parts(colors, color_mode)

    conn = get_raw_connection()
    conn.create_function("mc_norm_text", 1, normalize_search_text)
    cursor = conn.cursor()

    conds = []
    params = []
    if query:
        like = f"%{query}%"
        conds.append("(c.name LIKE ? OR c.type_line LIKE ? OR c.oracle_text LIKE ?)")
        params += [like, like, like]
    if sets:
        placeholders = ",".join("?" for _ in sets)
        conds.append(f"c.set_code IN ({placeholders})")
        params += sets
    if rarities:
        placeholders = ",".join("?" for _ in rarities)
        conds.append(f"c.rarity IN ({placeholders})")
        params += rarities
    if cmc is not None:
        conds.append("c.cmc = ?")
        params.append(cmc)
    if card_name:
        conds.append("c.name LIKE ? ESCAPE '\\'")
        params.append(_like_pattern(card_name))
    if card_text:
        conds.append("mc_norm_text(c.oracle_text) LIKE ? ESCAPE '\\'")
        params.append(_like_pattern(normalize_search_text(card_text)))
    if card_type:
        conds.append("c.type_line LIKE ? ESCAPE '\\'")
        params.append(_like_pattern(card_type))
    if abilities:
        pattern = _like_pattern(normalize_search_text(abilities))
        conds.append(
            "(EXISTS (SELECT 1 FROM card_keywords k "
            "WHERE k.card_id = c.id AND k.keyword LIKE ? ESCAPE '\\') "
            "OR (NOT EXISTS (SELECT 1 FROM card_keywords k WHERE k.card_id = c.id) "
            "AND mc_norm_text(c.oracle_text) LIKE ? ESCAPE '\\'))"
        )
        params += [pattern, pattern]
    for color in included_colors:
        conds.append("c.color_identity LIKE ?")
        params.append(f'%"{color}"%')
    for color in excluded_colors:
        conds.append("COALESCE(c.color_identity, '[]') NOT LIKE ?")
        params.append(f'%"{color}"%')
    if require_colorless:
        conds.append("COALESCE(json_array_length(c.color_identity), 0) = 0")
    if owned:
        conds.append("EXISTS (SELECT 1 FROM user_collection x WHERE x.card_id = c.id)")
    if price_min is not None:
        # Prices are stored as JSON strings; CAST so the numeric bound
        # compares numerically (text sorts above every number in SQLite).
        conds.append(f"CAST(json_extract(c.prices, '$.{price_key}') AS REAL) >= ?")
        params.append(price_min)
    if price_max is not None:
        conds.append(f"CAST(json_extract(c.prices, '$.{price_key}') AS REAL) <= ?")
        params.append(price_max)

    where = ("WHERE " + " AND ".join(conds)) if conds else ""
    cursor.execute(f"SELECT COUNT(*) FROM cards c {where}", params)
    total_results = cursor.fetchone()[0]

    offset = (page - 1) * per_page
    cursor.execute(
        f"""
        SELECT c.*,
               COALESCE(SUM(CASE WHEN uc.is_foil = 0 THEN uc.quantity END), 0) AS nf,
               COALESCE(SUM(CASE WHEN uc.is_foil = 1 THEN uc.quantity END), 0) AS f
        FROM cards c
        LEFT JOIN user_collection uc ON uc.card_id = c.id
        {where}
        GROUP BY c.id
        ORDER BY c.name COLLATE NOCASE
        LIMIT ? OFFSET ?
    """,
        params + [per_page, offset],
    )
    rows = cursor.fetchall()
    results = [card_dict_from_row(row, row[-2], row[-1], currency, cursor=cursor) for row in rows]
    conn.close()

    total_pages = max(1, (total_results + per_page - 1) // per_page) if total_results else 1
    page = min(page, total_pages)
    return {
        "query": query,
        "card_name": card_name,
        "card_text": card_text,
        "card_type": card_type,
        "abilities": abilities,
        "sets": sets,
        "rarities": rarities,
        "colors": colors,
        "color_mode": color_mode,
        "cmc_raw": cmc_raw,
        "price_min_raw": price_min_raw,
        "price_max_raw": price_max_raw,
        "owned": owned,
        "page": page,
        "per_page": per_page,
        "total_pages": total_pages,
        "total_results": total_results,
        "results": results,
        "engine": engine,
        "filters_qs": filters_qs,
    }


@routes.route("/search")
def search_cards():
    """Advanced search: free text + structured fields + filters over the
    cards table."""
    res = run_card_search(request.args)
    query = res["query"]
    card_name = res["card_name"]
    card_text = res["card_text"]
    card_type = res["card_type"]
    abilities = res["abilities"]
    sets = res["sets"]
    rarities = res["rarities"]
    colors = res["colors"]
    color_mode = res["color_mode"]
    cmc_raw = res["cmc_raw"]
    price_min_raw = res["price_min_raw"]
    price_max_raw = res["price_max_raw"]
    owned = res["owned"]
    page = res["page"]
    per_page = res["per_page"]
    total_pages = res["total_pages"]
    total_results = res["total_results"]
    results = res["results"]
    engine = res["engine"]
    filters_qs = res["filters_qs"]

    conn = get_raw_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT s.code, s.name,
               EXISTS (SELECT 1 FROM cards c JOIN user_collection uc ON uc.card_id = c.id
                       WHERE c.set_code = s.code) AS owned
        FROM sets s
        WHERE s.code IS NOT NULL
        ORDER BY s.name
    """)
    all_sets = [
        {"code": code, "name": name, "owned": bool(owned_flag)}
        for code, name, owned_flag in cursor.fetchall()
    ]
    set_names = {s["code"]: s["name"] for s in all_sets}
    if owned:
        all_sets = [s for s in all_sets if s["owned"]]
    conn.close()

    # Selected sets render as tags above the filter input: names are shortened
    # to roughly 12 characters with "..", and when more tags are selected than
    # fit a trailing ".." tag signals the overflow.
    def _set_tag_label(name):
        return name if len(name) <= 12 else name[:12] + ".."

    selected_set_tags = [
        {
            "code": code,
            "name": set_names.get(code, code),
            "label": _set_tag_label(set_names.get(code, code)),
        }
        for code in sets
    ]
    selected_tags_shown = selected_set_tags[:4]
    selected_tags_overflow = len(selected_set_tags) > len(selected_tags_shown)

    # Selection scope: a stable key per query/filter combination (page excluded)
    # so a selection survives pagination but a new search starts fresh.
    selection_scope = "search-" + hashlib.sha1(filters_qs().encode("utf-8")).hexdigest()[:12]

    return render_template(
        "search.html",
        query=query,
        results=results,
        total_results=total_results,
        selection_scope=selection_scope,
        page=page,
        per_page=per_page,
        total_pages=total_pages,
        engine=engine,
        all_sets=all_sets,
        filters=filters_qs,
        selected_sets=sets,
        selected_set_tags=selected_tags_shown,
        selected_tags_overflow=selected_tags_overflow,
        selected_rarities=rarities,
        selected_colors=colors,
        color_mode=color_mode,
        card_name=card_name,
        card_text=card_text,
        card_type=card_type,
        abilities=abilities,
        cmc=cmc_raw,
        price_min=price_min_raw,
        price_max=price_max_raw,
        owned=owned,
    )


@routes.route("/api/card_search")
def card_search_api():
    """Search cards for the deck-builder add panel and the tile card picker.

    Returns up to 15 matches with name, mana cost, type, price, owned
    copies and image URLs (small thumbnail, art_crop). scope is one of owned_first (default), owned_only or all.
    """
    q = normalize_card_name((request.args.get("q") or "").strip())
    scope = request.args.get("scope") or "owned_first"
    if len(q) < 2:
        return jsonify({"results": []})

    conn = get_raw_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    like = f"%{q}%"
    cursor.execute(
        """
        SELECT c.name, c.mana_cost, c.prices, c.image_uris, c.type_line,
               COALESCE(SUM(CASE WHEN uc.is_foil = 0 THEN uc.quantity END), 0) AS nf,
               COALESCE(SUM(CASE WHEN uc.is_foil = 1 THEN uc.quantity END), 0) AS f,
               c.card_faces
        FROM cards c
        LEFT JOIN user_collection uc ON uc.card_id = c.id
        WHERE c.name LIKE ? OR c.type_line LIKE ?
        GROUP BY c.id
        ORDER BY c.name COLLATE NOCASE
        LIMIT 60
    """,
        (like, like),
    )
    currency = get_currency()
    results = []
    for row in cursor.fetchall():
        own = (row["nf"] or 0) + (row["f"] or 0)
        if scope == "owned_only" and own == 0:
            continue
        img = card_image_uris(
            parse_json_or_none(row["image_uris"]), parse_json_or_none(row["card_faces"])
        )
        results.append(
            {
                "name": row["name"],
                "mana_cost": row["mana_cost"] or "",
                "type_line": row["type_line"] or "",
                "own": own,
                "price": price_with_fallback(cursor, row["name"], row["prices"], False, currency),
                "image": img.get("small") or img.get("normal"),
                "art_crop": img.get("art_crop"),
            }
        )
    conn.close()

    if scope == "owned_first":
        results.sort(key=lambda r: (r["own"] == 0, r["name"].lower()))
    return jsonify({"results": results[:15]})


def _selection_card_ids(data):
    """Deduplicated card ids from a selection action payload, in input order."""
    raw = data.get("card_ids") or []
    if not isinstance(raw, list):
        return []
    ids = []
    seen = set()
    for card_id in raw:
        if not card_id:
            continue
        card_id = str(card_id)
        if card_id not in seen:
            seen.add(card_id)
            ids.append(card_id)
    return ids


def _selection_cards(cursor, card_ids):
    """Resolve card ids to (id, name) rows, keeping the input order."""
    if not card_ids:
        return []
    placeholders = ",".join("?" for _ in card_ids)
    rows = cursor.execute(
        f"SELECT id, name FROM cards WHERE id IN ({placeholders})", card_ids
    ).fetchall()
    by_id = {row[0]: row[1] for row in rows}
    return [(card_id, by_id[card_id]) for card_id in card_ids if card_id in by_id]


def _selection_owned(cursor, card_ids):
    """Card ids from the input that exist in My Collection (either finish)."""
    if not card_ids:
        return set()
    placeholders = ",".join("?" for _ in card_ids)
    rows = cursor.execute(
        "SELECT card_id FROM user_collection "
        f"WHERE card_id IN ({placeholders}) GROUP BY card_id "
        "HAVING SUM(quantity) > 0",
        card_ids,
    ).fetchall()
    return {row[0] for row in rows}


@routes.route("/api/selection/options")
def selection_options():
    """Existing binders and decks for the reusable selection-mode pickers."""
    conn = get_raw_connection()
    cursor = conn.cursor()
    default_id = collection_repo.default_group_id(db.get_session())
    binders = [
        {"id": row[0], "name": row[1]}
        for row in cursor.execute(
            """
            SELECT id, name FROM collection_groups
            WHERE set_code IS NULL AND id != ?
            ORDER BY name COLLATE NOCASE
        """,
            (default_id,),
        )
    ]
    decks = [
        {"id": row[0], "name": row[1]}
        for row in cursor.execute("SELECT id, name FROM decks ORDER BY name COLLATE NOCASE")
    ]
    conn.close()
    return jsonify({"success": True, "binders": binders, "decks": decks})


@routes.route("/api/selection/collection/preview", methods=["POST"])
def selection_collection_preview():
    """Before/after My Collection quantities for the batch add confirmation."""
    data = request.get_json(silent=True) or {}
    card_ids = _selection_card_ids(data)
    if not card_ids:
        return jsonify({"success": False, "message": "No cards selected"}), 400
    conn = get_raw_connection()
    cursor = conn.cursor()
    cards = _selection_cards(cursor, card_ids)
    if not cards:
        conn.close()
        return jsonify({"success": False, "message": "No valid cards selected"}), 400
    items = []
    for card_id, name in cards:
        before = cursor.execute(
            "SELECT quantity FROM user_collection WHERE card_id = ? AND is_foil = 0",
            (card_id,),
        ).fetchone()
        before = before[0] if before else 0
        items.append(
            {
                "card_id": card_id,
                "name": name,
                "before": before,
                "after": before + 1,
            }
        )
    conn.close()
    return jsonify({"success": True, "count": len(items), "items": items})


@routes.route("/api/selection/collection/add", methods=["POST"])
def selection_collection_add():
    """Add 1 non-foil copy of each selected card to My Collection (the pool)."""
    data = request.get_json(silent=True) or {}
    card_ids = _selection_card_ids(data)
    if not card_ids:
        return jsonify({"success": False, "message": "No cards selected"}), 400
    conn = get_raw_connection()
    cursor = conn.cursor()
    cards = _selection_cards(cursor, card_ids)
    if not cards:
        conn.close()
        return jsonify({"success": False, "message": "No valid cards selected"}), 400
    conn.close()
    with db.unit_of_work() as session:
        for card_id, _name in cards:
            collection.add_to_pool(session, card_id, 1, is_foil=False)
    return jsonify(
        {
            "success": True,
            "added": len(cards),
            "message": f"Added {len(cards)} card(s) to My Collection",
        }
    )


@routes.route("/api/selection/collection/delete", methods=["POST"])
def selection_collection_delete():
    """Completely remove selected owned cards from My Collection and binders."""
    data = request.get_json(silent=True) or {}
    card_ids = _selection_card_ids(data)
    if not card_ids:
        return jsonify({"success": False, "message": "No cards selected"}), 400
    conn = get_raw_connection()
    cursor = conn.cursor()
    cards = _selection_cards(cursor, card_ids)
    if not cards:
        conn.close()
        return jsonify({"success": False, "message": "No valid cards selected"}), 400
    owned = _selection_owned(cursor, [card_id for card_id, _name in cards])
    if not owned:
        conn.close()
        return jsonify(
            {
                "success": False,
                "message": "Selected cards are not in My Collection",
            }
        ), 400
    conn.close()
    with db.unit_of_work() as session:
        for card_id in owned:
            collection.remove_completely(session, card_id)
    return jsonify(
        {
            "success": True,
            "removed": len(owned),
            "message": f"Removed {len(owned)} card(s) from My Collection",
        }
    )


@routes.route("/api/selection/binder", methods=["POST"])
def selection_add_to_binder():
    """Add the selection to an existing binder or create a new binder with it."""
    data = request.get_json(silent=True) or {}
    card_ids = _selection_card_ids(data)
    if not card_ids:
        return jsonify({"success": False, "message": "No cards selected"}), 400
    new_name = (data.get("new_name") or "").strip()
    binder_id = data.get("binder_id")
    conn = get_raw_connection()
    cursor = conn.cursor()
    cards = _selection_cards(cursor, card_ids)
    if not cards:
        conn.close()
        return jsonify({"success": False, "message": "No valid cards selected"}), 400
    owned = _selection_owned(cursor, [card_id for card_id, _name in cards])
    members = [(card_id, name) for card_id, name in cards if card_id in owned]
    if not members:
        conn.close()
        return jsonify(
            {
                "success": False,
                "message": "Selected cards are not in My Collection yet",
            }
        ), 400
    conn.close()
    if not new_name:
        try:
            binder_id = int(binder_id)
        except (TypeError, ValueError):
            return jsonify(
                {"success": False, "message": "Choose a binder or enter a new name"}
            ), 400
        if not collection.is_custom_binder(db.get_session(), binder_id):
            return jsonify({"success": False, "message": "Binder not found"}), 400
    with db.unit_of_work() as session:
        if new_name:
            binder_id = collection.create_binder(session, new_name)
        for card_id, _name in members:
            collection.add_membership(session, binder_id, card_id)
        collection.touch_binder(session, binder_id)
    return jsonify(
        {
            "success": True,
            "binder_id": binder_id,
            "added": len(members),
            "message": f"Added {len(members)} card(s) to binder",
        }
    )


@routes.route("/api/selection/deck", methods=["POST"])
def selection_add_to_deck():
    """Add the selection to an existing deck or create a new deck prefilled with it."""
    data = request.get_json(silent=True) or {}
    card_ids = _selection_card_ids(data)
    if not card_ids:
        return jsonify({"success": False, "message": "No cards selected"}), 400
    new_name = (data.get("new_name") or "").strip()
    deck_id = data.get("deck_id")
    conn = get_raw_connection()
    cursor = conn.cursor()
    if new_name:
        cursor.execute(
            "INSERT INTO decks (name, description, format) VALUES (?, ?, ?)",
            (new_name, None, None),
        )
        deck_id = cursor.lastrowid
    else:
        try:
            deck_id = int(deck_id)
        except (TypeError, ValueError):
            conn.close()
            return jsonify({"success": False, "message": "Choose a deck or enter a new name"}), 400
        if not cursor.execute("SELECT 1 FROM decks WHERE id = ?", (deck_id,)).fetchone():
            conn.close()
            return jsonify({"success": False, "message": "Deck not found"}), 400
    cards = _selection_cards(cursor, card_ids)
    if not cards:
        conn.close()
        return jsonify({"success": False, "message": "No valid cards selected"}), 400
    for _card_id, card_name in cards:
        row = cursor.execute(
            "SELECT quantity FROM deck_cards WHERE deck_id = ? AND card_name = ? "
            "AND is_sideboard = FALSE",
            (deck_id, card_name),
        ).fetchone()
        if row:
            cursor.execute(
                "UPDATE deck_cards SET quantity = ? WHERE deck_id = ? AND card_name = ? "
                "AND is_sideboard = FALSE",
                (row[0] + 1, deck_id, card_name),
            )
        else:
            cursor.execute(
                "INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard) "
                "VALUES (?, ?, 1, FALSE)",
                (deck_id, card_name),
            )
    if not cursor.execute("SELECT image_url FROM decks WHERE id = ?", (deck_id,)).fetchone()[0]:
        for _card_id, card_name in cards:
            pick = cursor.execute(
                "SELECT image_uris FROM cards WHERE name = ? "
                'ORDER BY (image_uris IS NULL OR image_uris = ""), created_at DESC LIMIT 1',
                (card_name,),
            ).fetchone()
            img = None
            if pick:
                parsed = parse_json_or_none(pick[0]) or {}
                img = parsed.get("art_crop") or parsed.get("normal")
            if img:
                set_tile_image(cursor, "decks", deck_id, img)
                break
    cursor.execute("UPDATE decks SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (deck_id,))
    conn.commit()
    conn.close()
    return jsonify(
        {
            "success": True,
            "deck_id": deck_id,
            "added": len(cards),
            "message": f"Added {len(cards)} card(s) to deck",
        }
    )


@routes.route("/api/selection/export", methods=["POST"])
def selection_export():
    """Download the selection as an Arena-format text file (1 copy per card)."""
    data = request.get_json(silent=True) or {}
    card_ids = _selection_card_ids(data)
    if not card_ids:
        return jsonify({"success": False, "message": "No cards selected"}), 400
    set_code = re.sub(r"[^a-zA-Z0-9_-]+", "", str(data.get("set_code") or "")).lower()
    filename = f"{set_code}-selection.txt" if set_code else "selection.txt"
    conn = get_raw_connection()
    cursor = conn.cursor()
    cards = _selection_cards(cursor, card_ids)
    conn.close()
    if not cards:
        return jsonify({"success": False, "message": "No valid cards selected"}), 400
    lines = "".join(f"1 {name}\n" for _card_id, name in cards)
    return Response(
        lines,
        mimetype="text/plain",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def view_theme_demo():
    """Theme demo page showing Kaldheim theme"""
    return render_template("theme_demo.html")


def get_deck_value(cursor, deck_id, currency="USD"):
    """Sum of best-printing price x quantity for every card in a deck (main + sideboard)."""
    cursor.execute(
        "SELECT card_name, SUM(quantity) FROM deck_cards WHERE deck_id = ? GROUP BY card_name",
        (deck_id,),
    )
    card_totals = cursor.fetchall()
    prices_by_name = get_best_prices_for_card_names(
        cursor, [name for name, _ in card_totals], currency
    )

    return deck_value(card_totals, prices_by_name)


def get_best_prices_for_card_names(cursor, card_names, currency="USD"):
    """Batch-resolve the non-foil price (in the given currency) for the best card of each name.

    Names are normalized before lookup, so legacy "A-" deck names resolve to
    the normalized card/twin. A card whose own prices are null falls back to
    its twin's price. A single query pulls the candidates per chunk, ordered by
    preferred card (one with image_uris, then most recently added).
    """
    unique_names = list(dict.fromkeys(normalize_card_name(name) for name in card_names if name))
    if not unique_names:
        return {}

    prices_by_normalized = {}
    CHUNK_SIZE = 500  # stay well under SQLite's default bound-parameter limit
    for i in range(0, len(unique_names), CHUNK_SIZE):
        chunk = unique_names[i : i + CHUNK_SIZE]
        placeholders = ",".join("?" for _ in chunk)
        cursor.execute(
            f"""
            SELECT name, prices, (image_uris IS NULL OR image_uris = '') AS no_image, created_at
            FROM cards
            WHERE name IN ({placeholders})
            ORDER BY name, no_image, created_at DESC
        """,
            chunk,
        )

        for name, prices, _no_image, _created_at in cursor.fetchall():
            key = normalize_card_name(name)
            if key in prices_by_normalized:
                continue  # already have the best card for this name (first row per name)
            price = price_with_fallback(cursor, key, prices, False, currency)
            if price:
                prices_by_normalized[key] = price
    return {
        name: prices_by_normalized[normalize_card_name(name)]
        for name in card_names
        if normalize_card_name(name) in prices_by_normalized
    }


@routes.route("/decks")
def decks():
    """Display all decks with ownership stats."""
    try:
        conn = get_raw_connection()
        cursor = conn.cursor()

        # Get all decks
        cursor.execute("""
            SELECT id, name, description, format, image_url, created_at, updated_at,
                   image_card_id, (SELECT c.artist FROM cards c WHERE c.id = decks.image_card_id)
            FROM decks
            ORDER BY updated_at DESC
        """)
        decks = cursor.fetchall()

        # Get every deck's cards in one query instead of two round-trips per deck
        cursor.execute("""
            SELECT deck_id, card_name, quantity, is_sideboard
            FROM deck_cards
            ORDER BY deck_id, card_name
        """)
        main_by_deck = {}
        sideboard_by_deck = {}
        all_card_names = []
        for deck_id, card_name, quantity, is_sideboard in cursor.fetchall():
            card_name = normalize_card_name(card_name)
            bucket = sideboard_by_deck if is_sideboard else main_by_deck
            bucket.setdefault(deck_id, []).append((card_name, quantity))
            all_card_names.append(card_name)

        # Resolve every card's price once instead of once per deck per card
        prices_by_name = get_best_prices_for_card_names(cursor, all_card_names, get_currency())

        # Copies owned per card name across the whole collection (any card, both finishes)
        cursor.execute("""
            SELECT c.name, COALESCE(SUM(uc.quantity), 0)
            FROM user_collection uc JOIN cards c ON c.id = uc.card_id
            GROUP BY c.name
        """)
        owned_by_name = dict(cursor.fetchall())

        # Distinct colors per deck (for the color pips next to each deck name),
        # resolved by normalized name so legacy "A-" deck rows still pick up colors.
        colors_by_deck = {}
        normalized_names = list(dict.fromkeys(all_card_names))
        if normalized_names:
            color_by_name = {}
            for i in range(0, len(normalized_names), 500):
                chunk = normalized_names[i : i + 500]
                ph = ",".join("?" for _ in chunk)
                for name, ci in cursor.execute(
                    f"SELECT name, color_identity FROM cards WHERE name IN ({ph})", chunk
                ):
                    color_by_name.setdefault(name, ci)
            for deck_id, rows in list(main_by_deck.items()) + list(sideboard_by_deck.items()):
                for card_name, _quantity in rows:
                    for letter in parse_json_or_none(color_by_name.get(card_name)) or []:
                        if letter in COLOR_ORDER:
                            colors_by_deck.setdefault(deck_id, set()).add(letter)

        deck_data = []
        for deck in decks:
            (
                deck_id,
                name,
                description,
                format_name,
                image_url,
                created_at,
                updated_at,
                image_card_id,
                image_artist,
            ) = deck

            main_deck = main_by_deck.get(deck_id, [])
            sideboard = sideboard_by_deck.get(deck_id, [])

            totals = {}
            for card_name, quantity in main_deck + sideboard:
                totals[card_name] = totals.get(card_name, 0) + quantity
            value = sum(
                prices_by_name[card_name] * quantity
                for card_name, quantity in totals.items()
                if card_name in prices_by_name
            )

            required = sum(totals.values())
            owned_copies = sum(
                min(owned_by_name.get(card_name, 0), quantity)
                for card_name, quantity in totals.items()
            )
            main_total = sum(q for _, q in main_deck)
            side_total = sum(q for _, q in sideboard)
            missing = [n for n in totals if n not in owned_by_name]

            deck_data.append(
                {
                    "id": deck_id,
                    "name": name,
                    "description": description,
                    "format": format_name,
                    "image_url": image_url,
                    "image_card_id": image_card_id,
                    "image_artist": image_artist,
                    "created_at": created_at,
                    "updated_at": updated_at,
                    "main_deck": main_deck,
                    "sideboard": sideboard,
                    "value": value,
                    "main_total": main_total,
                    "side_total": side_total,
                    "total_cards": required,
                    "owned_copies": owned_copies,
                    "missing": missing,
                    "pct": (owned_copies / required * 100) if required else 0,
                    "colors": "".join(
                        sorted(colors_by_deck.get(deck_id, ()), key=COLOR_ORDER.index)
                    ),
                }
            )

        conn.close()

        return render_template("decks.html", decks=deck_data)

    except Exception as e:
        return f"Error loading decks: {str(e)}", 500


@routes.route("/add_deck", methods=["POST"])
def add_deck():
    """Add a new deck"""
    try:
        data = request.get_json()
        name = data.get("name", "").strip()
        description = data.get("description", "").strip()
        format_name = data.get("format", "").strip()
        main_deck = data.get("main_deck", [])
        sideboard = data.get("sideboard", [])

        if not name:
            return jsonify({"success": False, "message": "Deck name is required"})

        conn = get_raw_connection()
        cursor = conn.cursor()

        # Insert deck
        cursor.execute(
            """
            INSERT INTO decks (name, description, format)
            VALUES (?, ?, ?)
        """,
            (name, description, format_name),
        )

        deck_id = cursor.lastrowid

        # Insert main deck cards
        for card in main_deck:
            card_name = normalize_card_name(card.get("name", "").strip())
            quantity = int(card.get("quantity", 1))
            if card_name:
                cursor.execute(
                    """
                    INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard)
                    VALUES (?, ?, ?, FALSE)
                """,
                    (deck_id, card_name, quantity),
                )

        # Insert sideboard cards
        for card in sideboard:
            card_name = normalize_card_name(card.get("name", "").strip())
            quantity = int(card.get("quantity", 1))
            if card_name:
                cursor.execute(
                    """
                    INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard)
                    VALUES (?, ?, ?, TRUE)
                """,
                    (deck_id, card_name, quantity),
                )

        conn.commit()
        conn.close()

        return jsonify({"success": True, "message": "Deck added successfully"})

    except Exception as e:
        return jsonify({"success": False, "message": f"Error adding deck: {str(e)}"})


@routes.route("/delete_deck", methods=["POST"])
def delete_deck():
    """Delete a deck"""
    try:
        data = request.get_json()
        deck_id = data.get("deck_id")

        if not deck_id:
            return jsonify({"success": False, "message": "Deck ID is required"})

        conn = get_raw_connection()
        cursor = conn.cursor()

        # Delete deck (cascade will delete deck_cards)
        cursor.execute("DELETE FROM decks WHERE id = ?", (deck_id,))

        conn.commit()
        conn.close()

        return jsonify({"success": True, "message": "Deck deleted successfully"})

    except Exception as e:
        return jsonify({"success": False, "message": f"Error deleting deck: {str(e)}"})


@routes.route("/deck/<int:deck_id>/clear", methods=["POST"])
def clear_deck(deck_id):
    """Remove every card from a deck without deleting the deck itself."""
    try:
        conn = get_raw_connection()
        cur = conn.cursor()
        cur.execute("SELECT id FROM decks WHERE id = ?", (deck_id,))
        if not cur.fetchone():
            conn.close()
            return jsonify({"success": False, "message": "Deck not found"}), 404
        cur.execute("DELETE FROM deck_cards WHERE deck_id = ?", (deck_id,))
        cur.execute("UPDATE decks SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (deck_id,))
        conn.commit()
        conn.close()
        return jsonify({"success": True, "message": "Deck emptied"})
    except Exception as e:
        return jsonify({"success": False, "message": f"Error emptying deck: {str(e)}"})


@routes.route("/delete_all_decks", methods=["POST"])
def delete_all_decks():
    """Delete all decks"""
    try:
        conn = get_raw_connection()
        cursor = conn.cursor()

        # Get count before deleting
        cursor.execute("SELECT COUNT(*) FROM decks")
        count_before = cursor.fetchone()[0]

        # Delete all decks (cascade will delete deck_cards)
        cursor.execute("DELETE FROM decks")

        conn.commit()
        conn.close()

        return jsonify(
            {
                "success": True,
                "message": f"Successfully deleted {count_before} decks from the database",
            }
        )
    except Exception as e:
        return jsonify({"success": False, "message": f"Error deleting decks: {str(e)}"})


def get_stored_deck_formats(cursor):
    """Distinct format keys present in stored card legality data, ordered."""
    formats = set()
    for (key,) in cursor.execute(
        "SELECT DISTINCT j.key FROM cards, json_each(cards.legalities) AS j "
        "WHERE cards.legalities IS NOT NULL AND json_valid(cards.legalities)"
    ):
        if key:
            formats.add(str(key).lower())
    for (format_name,) in cursor.execute(
        "SELECT DISTINCT format_name FROM card_legalities_history "
        "WHERE format_name IS NOT NULL AND format_name != ''"
    ):
        formats.add(str(format_name).lower())
    return order_formats(formats)


def compute_deck_warnings(cursor, format_name, main_cards, side_cards):
    """Non-blocking playability warnings for a deck in its selected format.

    `main_cards`/`side_cards` are rows from get_deck_card_rows (normalized
    card names). Loads the cards' legalities, then applies the rules in
    `domain.deck_rules`.
    """
    names = sorted({r["name"] for r in list(main_cards) + list(side_cards)})
    rows = []
    if names:
        placeholders = ",".join("?" for _ in names)
        rows = cursor.execute(
            f"SELECT name, legalities, color_identity, type_line "
            f"FROM cards WHERE name IN ({placeholders}) ORDER BY name, id",
            names,
        ).fetchall()
    return deck_warnings(format_name, main_cards, side_cards, build_card_info(rows))


@routes.route("/api/deck/<int:deck_id>/warnings")
def deck_warnings_api(deck_id):
    """Preview playability warnings for a format without saving the deck."""
    conn = get_raw_connection()
    cursor = conn.cursor()
    row = cursor.execute("SELECT format FROM decks WHERE id = ?", (deck_id,)).fetchone()
    if not row:
        conn.close()
        return jsonify({"warnings": [], "error": "Deck not found"}), 404
    format_name = request.args.get("format")
    if format_name is None:
        format_name = row[0]
    rows = get_deck_card_rows(cursor, deck_id, get_currency())
    main_cards = [r for r in rows if not r["is_sideboard"]]
    side_cards = [r for r in rows if r["is_sideboard"]]
    warnings = compute_deck_warnings(cursor, format_name, main_cards, side_cards)
    conn.close()
    return jsonify({"warnings": warnings, "format": format_name})


@routes.route("/deck/<int:deck_id>")
def deck_view(deck_id):
    """Deck builder: deck header + inline main/sideboard card tables."""
    try:
        conn = get_raw_connection()
        cursor = conn.cursor()

        cursor.execute(
            """
            SELECT id, name, description, format, image_url, created_at, updated_at,
                   image_card_id, (SELECT c.artist FROM cards c WHERE c.id = decks.image_card_id)
            FROM decks
            WHERE id = ?
        """,
            (deck_id,),
        )
        deck = cursor.fetchone()

        if not deck:
            conn.close()
            return "Deck not found", 404

        (
            deck_id,
            name,
            description,
            format_name,
            image_url,
            created_at,
            updated_at,
            image_card_id,
            image_artist,
        ) = deck
        currency = get_currency()
        deck_value = get_deck_value(cursor, deck_id, currency)
        rows = get_deck_card_rows(cursor, deck_id, currency)

        highlight_missing = [c for c in request.args.get("missing", "").split("|") if c]
        main_cards = [r for r in rows if not r["is_sideboard"]]
        side_cards = [r for r in rows if r["is_sideboard"]]
        main_total = sum(r["quantity"] for r in main_cards)
        side_total = sum(r["quantity"] for r in side_cards)
        required = main_total + side_total
        owned_copies = sum(min(r["in_collection"], r["quantity"]) for r in rows if not r["missing"])
        missing_names = sorted({r["name"] for r in rows if r["missing"]})
        unique_cards = len({r["name"] for r in rows})

        colors = deck_color_letters(cursor, deck_id)
        group_mode = request.args.get("group", "type")
        if group_mode not in DECK_GROUP_MODES:
            group_mode = "type"
        main_groups = group_deck_rows(main_cards, group_mode)
        side_groups = group_deck_rows(side_cards, group_mode)
        curve = deck_curve(rows)
        preview = next(
            (r["image"] for r in sorted(rows, key=lambda r: -r["quantity"]) if r["image"]),
            image_url,
        )
        checks = [
            f"{required} cards · {unique_cards} unique",
            f"Colors: {' · '.join(colors)}" if colors else "Colorless deck",
            (
                f"{len(missing_names)} missing from your collection"
                if missing_names
                else "All cards owned"
            ),
        ]
        stored_formats = get_stored_deck_formats(cursor)
        format_options = [(f, format_display_name(f)) for f in stored_formats]
        if format_name and not any(format_name.lower() == f.lower() for f in stored_formats):
            format_options.append((format_name, format_name))
        warnings = compute_deck_warnings(cursor, format_name, main_cards, side_cards)

        deck_data = {
            "id": deck_id,
            "name": name,
            "description": description,
            "format": format_name,
            "image_url": image_url,
            "image_card_id": image_card_id,
            "image_artist": image_artist,
            "created_at": created_at,
            "updated_at": updated_at,
            "main_cards": main_cards,
            "side_cards": side_cards,
            "main_total": main_total,
            "side_total": side_total,
            "total_cards": required,
            "unique_cards": unique_cards,
            "owned_copies": owned_copies,
            "missing_names": missing_names,
            "value": deck_value,
            "colors": colors,
            "main_groups": main_groups,
            "side_groups": side_groups,
            "group_mode": group_mode,
            "group_label": DECK_GROUP_LABELS[group_mode],
            "group_options": [(m, DECK_GROUP_LABELS[m]) for m in DECK_GROUP_MODES],
            "curve": curve,
            "preview": preview,
            "checks": checks,
            "warnings": warnings,
            "format_options": format_options,
            "pct": (owned_copies / required * 100) if required else 0,
        }
        all_sets = [
            {"code": code, "name": sname, "owned": bool(owned_flag)}
            for code, sname, owned_flag in cursor.execute(
                "SELECT s.code, s.name, "
                "EXISTS (SELECT 1 FROM cards c JOIN user_collection uc ON uc.card_id = c.id "
                "WHERE c.set_code = s.code) AS owned "
                "FROM sets s WHERE s.code IS NOT NULL ORDER BY s.name"
            ).fetchall()
        ]
        conn.close()
        return render_template(
            "deck_view.html",
            deck=deck_data,
            missing_cards=highlight_missing,
            currency=currency,
            all_sets=all_sets,
        )

    except Exception as e:
        return f"Error loading deck: {str(e)}", 500


@routes.route("/deck/<int:deck_id>/cards", methods=["POST"])
def deck_cards_route(deck_id):
    """Add/update/remove a card row in a deck (main deck or sideboard), by name.

    quantity <= 0 removes the row; otherwise the (name, sideboard) row quantity is set.
    Set move=true to relocate a card to the other zone: the destination row is
    created/updated and the source row is deleted in the same transaction.
    Missing card names are synced from Scryfall before being accepted.
    """
    try:
        data = request.get_json() or {}
        name = normalize_card_name((data.get("name") or "").strip())
        quantity = int(data.get("quantity", 1))
        is_sideboard = bool(data.get("is_sideboard", False))
        moving = bool(data.get("move", False))
        if not name:
            return jsonify({"success": False, "message": "Card name is required"})

        conn = get_raw_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM decks WHERE id = ?", (deck_id,))
        if not cursor.fetchone():
            conn.close()
            return jsonify({"success": False, "message": "Deck not found"}), 404

        cursor.execute("SELECT COUNT(*) FROM cards WHERE name = ?", (name,))
        if cursor.fetchone()[0] == 0:
            still_missing = catalog_sync.sync_missing_cards([name])
            if still_missing:
                conn.close()
                return jsonify({"success": False, "message": f'"{name}" not found on Scryfall'})
            cursor.execute("SELECT COUNT(*) FROM cards WHERE name = ?", (name,))

        if quantity <= 0:
            cursor.execute(
                "DELETE FROM deck_cards WHERE deck_id = ? AND card_name = ? AND is_sideboard = ?",
                (deck_id, name, is_sideboard),
            )
        else:
            cursor.execute(
                "UPDATE deck_cards SET quantity = ? WHERE deck_id = ? AND card_name = ? AND is_sideboard = ?",
                (quantity, deck_id, name, is_sideboard),
            )
            if cursor.rowcount == 0:
                cursor.execute(
                    "INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard) VALUES (?, ?, ?, ?)",
                    (deck_id, name, quantity, is_sideboard),
                )
            if moving:
                # A move must not leave a copy behind in the zone it came from.
                cursor.execute(
                    "DELETE FROM deck_cards WHERE deck_id = ? AND card_name = ? AND is_sideboard = ?",
                    (deck_id, name, not is_sideboard),
                )

        # Use the first added card's art as the deck cover until the user changes it.
        cursor.execute("SELECT image_url FROM decks WHERE id = ?", (deck_id,))
        if not cursor.fetchone()[0]:
            cursor.execute(
                """
                SELECT image_uris FROM cards
                WHERE name = ?
                ORDER BY (image_uris IS NULL OR image_uris = ''), created_at DESC LIMIT 1
            """,
                (name,),
            )
            pick = cursor.fetchone()
            img = None
            if pick:
                parsed = parse_json_or_none(pick[0]) or {}
                img = parsed.get("art_crop") or parsed.get("normal")
            set_tile_image(cursor, "decks", deck_id, img)
            cursor.execute(
                "UPDATE decks SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (deck_id,)
            )
        else:
            cursor.execute(
                "UPDATE decks SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (deck_id,)
            )
        conn.commit()

        currency = get_currency()
        value = get_deck_value(cursor, deck_id, currency)
        cursor.execute(
            "SELECT COALESCE(SUM(quantity), 0) FROM deck_cards WHERE deck_id = ? AND is_sideboard = FALSE",
            (deck_id,),
        )
        main_total = cursor.fetchone()[0]
        cursor.execute(
            "SELECT COALESCE(SUM(quantity), 0) FROM deck_cards WHERE deck_id = ? AND is_sideboard = TRUE",
            (deck_id,),
        )
        side_total = cursor.fetchone()[0]
        conn.close()
        return jsonify(
            {
                "success": True,
                "main_total": main_total,
                "side_total": side_total,
                "value": value,
                "message": "Saved",
            }
        )
    except ScryfallRateLimited as e:
        return rate_limited_response(e)
    except Exception as e:
        return jsonify({"success": False, "message": f"Error: {str(e)}"})


@routes.route("/deck/<int:deck_id>/add_to_collection", methods=["POST"])
def add_deck_to_collection(deck_id):
    """Ensure the pool holds the deck's cards (main + sideboard) in a deck binder.

    Reuses the custom "Deck: <name>" binder on repeat calls; ownership is
    ensured without double counting (a card already owned at or above the
    deck's quantity is left alone). Cards not found locally are synced from
    Scryfall the same way /update_deck does; whatever still can't be found is
    left out.
    """
    try:
        conn = get_raw_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM decks WHERE id = ?", (deck_id,))
        deck_row = cursor.fetchone()
        if not deck_row:
            conn.close()
            return jsonify({"success": False, "message": "Deck not found"}), 404
        deck_name = deck_row[0]

        cursor.execute(
            "SELECT card_name, SUM(quantity) FROM deck_cards WHERE deck_id = ? GROUP BY card_name",
            (deck_id,),
        )
        card_totals = cursor.fetchall()
        conn.close()

        if not card_totals:
            return jsonify({"success": False, "message": "This deck has no cards to add"})

        # Legacy "A-" deck names resolve by normalized name; merge duplicates.
        merged = {}
        for raw_name, quantity in card_totals:
            key = normalize_card_name(raw_name)
            merged[key] = merged.get(key, 0) + quantity
        card_totals = list(merged.items())

        missing_set = set(validate_cards_in_database([name for name, _ in card_totals]))
        if missing_set:
            missing_set = set(catalog_sync.sync_missing_cards(list(missing_set)))

        group_name = f"Deck: {deck_name}"
        with db.unit_of_work() as session:
            group_id = collection.deck_binder(session, deck_name)
            added = 0
            for card_name, quantity in card_totals:
                if card_name in missing_set:
                    continue
                card = cards_repo.best_printing_by_name(session, card_name)
                if card is None:
                    missing_set.add(card_name)
                    continue
                # Ownership goes to the pool (ensure at least the deck's count);
                # the "Deck:" binder records membership only.
                collection.ensure_minimum(
                    session, card.id, min_quantity=quantity, is_foil=False, group_id=group_id
                )
                added += 1

        return jsonify(
            {
                "success": True,
                "group_id": group_id,
                "group_name": group_name,
                "added": added,
                "missing_cards": sorted(missing_set),
                "message": f'Added {added} card(s) to "{group_name}"',
            }
        )
    except ScryfallRateLimited as e:
        return rate_limited_response(e)
    except Exception as e:
        return jsonify({"success": False, "message": f"Error adding deck to collection: {str(e)}"})


@routes.route("/deck/new")
def deck_new():
    """Open an unsaved template deck in the builder (not stored until saved)."""
    conn = get_raw_connection()
    cursor = conn.cursor()
    stored_formats = get_stored_deck_formats(cursor)
    format_options = [(f, format_display_name(f)) for f in stored_formats]
    all_sets = [
        {"code": code, "name": sname, "owned": bool(owned_flag)}
        for code, sname, owned_flag in cursor.execute(
            "SELECT s.code, s.name, "
            "EXISTS (SELECT 1 FROM cards c JOIN user_collection uc ON uc.card_id = c.id "
            "WHERE c.set_code = s.code) AS owned "
            "FROM sets s WHERE s.code IS NOT NULL ORDER BY s.name"
        ).fetchall()
    ]
    conn.close()
    deck_data = {
        "id": None,
        "name": "Untitled deck",
        "description": None,
        "format": "",
        "image_url": None,
        "created_at": None,
        "updated_at": None,
        "main_cards": [],
        "side_cards": [],
        "main_total": 0,
        "side_total": 0,
        "total_cards": 0,
        "unique_cards": 0,
        "owned_copies": 0,
        "missing_names": [],
        "value": 0,
        "colors": [],
        "main_groups": [],
        "side_groups": [],
        "group_mode": "type",
        "group_label": DECK_GROUP_LABELS["type"],
        "group_options": [(m, DECK_GROUP_LABELS[m]) for m in DECK_GROUP_MODES],
        "curve": [],
        "preview": None,
        "checks": ["0 cards · 0 unique", "Colorless deck", "All cards owned"],
        "warnings": [],
        "format_options": format_options,
        "pct": 0,
        "is_new": True,
    }
    return render_template(
        "deck_view.html",
        deck=deck_data,
        missing_cards=[],
        currency=get_currency(),
        all_sets=all_sets,
    )


@routes.route("/api/deck/save_draft", methods=["POST"])
def save_deck_draft():
    """Persist the unsaved template deck and its card list."""
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip() or "Untitled deck"
    description = (data.get("description") or "").strip()
    format_name = (data.get("format") or "").strip()
    image_url = (data.get("image_url") or "").strip() or None
    cards = data.get("cards") or []

    merged = {}
    for entry in cards:
        card_name = normalize_card_name((entry.get("name") or "").strip())
        if not card_name:
            continue
        quantity = int(entry.get("quantity") or 0)
        if quantity <= 0:
            continue
        key = (card_name, bool(entry.get("is_sideboard")))
        merged[key] = merged.get(key, 0) + quantity

    names = sorted({key[0] for key in merged})
    missing = validate_cards_in_database(names)
    if missing:
        still_missing = catalog_sync.sync_missing_cards(missing)
        missing_set = set(still_missing)
        merged = {k: q for k, q in merged.items() if k[0] not in missing_set}
        names = sorted({key[0] for key in merged})
    else:
        still_missing = []

    conn = get_raw_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO decks (name, description, format) VALUES (?, ?, ?)",
        (name, description, format_name),
    )
    deck_id = cursor.lastrowid
    set_tile_image(cursor, "decks", deck_id, image_url)
    for (card_name, is_sideboard), quantity in merged.items():
        cursor.execute(
            "INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard) "
            "VALUES (?, ?, ?, ?)",
            (deck_id, card_name, quantity, int(is_sideboard)),
        )
    # Use the first card's art as cover when no cover was supplied.
    if not image_url and names:
        cursor.execute(
            "SELECT image_uris FROM cards WHERE name = ? "
            "ORDER BY (image_uris IS NULL OR image_uris = ''), created_at DESC LIMIT 1",
            (names[0],),
        )
        pick = cursor.fetchone()
        if pick:
            parsed = parse_json_or_none(pick[0]) or {}
            img = parsed.get("art_crop") or parsed.get("normal")
            if img:
                set_tile_image(cursor, "decks", deck_id, img)
    conn.commit()
    conn.close()
    return jsonify(
        {
            "success": True,
            "deck_id": deck_id,
            "missing_cards": sorted(still_missing),
            "name": name,
        }
    )


@routes.route("/api/deck/<int:deck_id>/rename", methods=["POST"])
def deck_rename_api(deck_id):
    """Rename a deck (used by the click-to-edit title on the deck builder)."""
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"success": False, "message": "Deck name is required"}), 400
    conn = get_raw_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM decks WHERE id = ?", (deck_id,))
    if not cursor.fetchone():
        conn.close()
        return jsonify({"success": False, "message": "Deck not found"}), 404
    cursor.execute(
        "UPDATE decks SET name = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (name, deck_id),
    )
    conn.commit()
    conn.close()
    return jsonify({"success": True, "name": name})


@routes.route("/api/deck_advanced_search")
def deck_advanced_search_api():
    """Advanced card search results for the deck builder's search panel."""
    res = run_card_search(request.args, per_page=60)
    results = []
    for r in res["results"]:
        img = r.get("image_uris") or {}
        if not isinstance(img, dict):
            img = {}
        image = img.get("small") or img.get("normal")
        if not image:
            for face in r.get("card_faces") or []:
                face_img = (face or {}).get("image_uris") or {}
                image = face_img.get("small") or face_img.get("normal")
                if image:
                    break
        own = (r.get("qty_regular") or 0) + (r.get("qty_foil") or 0)
        results.append(
            {
                "id": r.get("id"),
                "name": r.get("name") or "",
                "mana_cost": r.get("mana_cost") or "",
                "type_line": r.get("type_line") or "",
                "oracle_text": r.get("oracle_text") or "",
                "abilities": [],
                "own": own,
                "price": r.get("price"),
                "image": image,
            }
        )
    card_ids = [r["id"] for r in results if r.get("id")]
    if card_ids:
        conn = get_raw_connection()
        placeholders = ",".join("?" for _ in card_ids)
        keywords_by_id = {}
        for card_id, keyword in conn.execute(
            f"SELECT card_id, keyword FROM card_keywords WHERE card_id IN ({placeholders})",
            card_ids,
        ):
            keywords_by_id.setdefault(card_id, []).append(keyword)
        conn.close()
        for r in results:
            r["abilities"] = keywords_by_id.get(r.get("id"), [])
    return jsonify(
        {
            "results": results,
            "total_results": res["total_results"],
            "engine": res["engine"],
        }
    )


@routes.route("/deck/<int:deck_id>/edit")
def deck_edit(deck_id):
    """Editing now happens inline on the builder page."""
    return redirect(url_for("deck_view", deck_id=deck_id))


def get_deck_card_rows(cursor, deck_id, currency="USD"):
    """Rows for the deck builder: per (name, main/side) with best-printing details,
    ownership by name, price and image for the cover thumbnails."""
    cursor.execute(
        """
        SELECT dc.card_name, dc.quantity, dc.is_sideboard
        FROM deck_cards dc
        WHERE dc.deck_id = ?
        ORDER BY dc.is_sideboard, dc.card_name
    """,
        (deck_id,),
    )
    entries = cursor.fetchall()
    if not entries:
        return []
    entries = merge_deck_entries(entries)
    names = list(dict.fromkeys(n for n, _, _ in entries))
    placeholders = ",".join("?" for _ in names)

    cursor.execute(
        f"""
        SELECT name, type_line, mana_cost, cmc, prices, image_uris, colors
        FROM cards
        WHERE name IN ({placeholders})
        ORDER BY name, (image_uris IS NULL OR image_uris = ''), created_at DESC
    """,
        names,
    )
    best = {}
    for name, type_line, mana_cost, cmc, prices, image_uris, colors in cursor.fetchall():
        if name in best:
            continue
        img = parse_json_or_none(image_uris) or {}
        best[name] = {
            "name": name,
            "type_line": type_line,
            "mana_cost": mana_cost,
            "cmc": cmc or 0,
            "price": price_with_fallback(cursor, name, prices, False, currency),
            "image": img.get("normal") or img.get("small") or img.get("art_crop"),
            "colors": parse_json_or_none(colors) or [],
        }

    cursor.execute(
        f"""
        SELECT c.name, COALESCE(SUM(uc.quantity), 0)
        FROM user_collection uc JOIN cards c ON c.id = uc.card_id
        WHERE c.name IN ({placeholders})
        GROUP BY c.name
    """,
        names,
    )
    owner = dict(cursor.fetchall())

    cursor.execute(f"SELECT DISTINCT name FROM cards WHERE name IN ({placeholders})", names)
    existing = {r[0] for r in cursor.fetchall()}

    return build_deck_rows(entries, best, owner, existing)


def deck_color_letters(cursor, deck_id):
    """Distinct WUBRG color letters across every card in a deck, in WUBRG order."""
    rows = cursor.execute(
        "SELECT card_name FROM deck_cards WHERE deck_id = ?", (deck_id,)
    ).fetchall()
    names = list(dict.fromkeys(normalize_card_name(name) for (name,) in rows if name))
    if not names:
        return ""
    placeholders = ",".join("?" for _ in names)
    identities = [
        ci
        for (ci,) in cursor.execute(
            f"SELECT DISTINCT color_identity FROM cards WHERE name IN ({placeholders})", names
        ).fetchall()
    ]
    return color_letters_from_identities(identities)


def validate_cards_in_database(card_names):
    """Check if all card names exist in the database"""
    try:
        conn = get_raw_connection()
        cursor = conn.cursor()

        missing_cards = []
        for raw_name in card_names:
            card_name = normalize_card_name(raw_name)
            cursor.execute("SELECT COUNT(*) FROM cards WHERE name = ?", (card_name,))
            count = cursor.fetchone()[0]
            if count == 0:
                missing_cards.append(card_name)

        conn.close()
        return missing_cards

    except Exception as e:
        logger.warning(f"Error validating cards: {e}")
        return card_names  # Return all cards as missing if error


def rate_limited_response(error):
    """JSON error for routes that hit Scryfall's rate limit (same shape as other failures)."""
    return jsonify({"success": False, "message": str(error)})


@routes.errorhandler(ScryfallRateLimited)
def handle_scryfall_rate_limited(error):
    return rate_limited_response(error)


@routes.route("/update_deck", methods=["POST"])
def update_deck():
    """Create or update a deck with validation"""
    try:
        data = request.form
        deck_id = data.get("deck_id") or None
        deck_id = int(deck_id) if deck_id else None
        name = data.get("name", "").strip()
        description = data.get("description", "").strip()
        format_name = data.get("format", "").strip()
        main_deck_text = data.get("main_deck_text", "").strip()
        sideboard_text = data.get("sideboard_text", "").strip()
        image_url = (data.get("image_url") or "").strip() or None

        if not name:
            return jsonify({"success": False, "message": "Deck name is required"})

        # Metadata-only save (edit modal): update the header fields, leave cards alone.
        if "main_deck_text" not in data and "sideboard_text" not in data:
            if not deck_id:
                return jsonify({"success": False, "message": "Deck ID is required"})
            conn = get_raw_connection()
            cursor = conn.cursor()
            cursor.execute(
                """
                UPDATE decks
                SET name = ?, description = ?, format = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """,
                (name, description, format_name, deck_id),
            )
            set_tile_image(cursor, "decks", deck_id, image_url)
            upload = request.files.get("image_file")
            if upload and upload.filename:
                saved_url = save_deck_image(upload, deck_id, name)
                if saved_url:
                    set_tile_image(cursor, "decks", deck_id, saved_url)
            conn.commit()
            conn.close()
            return jsonify(
                {
                    "success": True,
                    "message": "Deck updated",
                    "deck_id": deck_id,
                    "missing_cards": [],
                }
            )

        # Parse deck lists
        main_deck = parse_decklist_text(main_deck_text)
        sideboard = parse_decklist_text(sideboard_text)

        # Get all unique card names for validation
        all_card_names = set()
        for card in main_deck + sideboard:
            all_card_names.add(card["name"])

        # Validate cards exist in database, syncing any missing ones from Scryfall
        missing_cards = validate_cards_in_database(list(all_card_names))
        if missing_cards:
            missing_cards = catalog_sync.sync_missing_cards(missing_cards)

        # Drop any cards that still can't be found
        missing_set = set(missing_cards)
        main_deck = [card for card in main_deck if card["name"] not in missing_set]
        sideboard = [card for card in sideboard if card["name"] not in missing_set]

        conn = get_raw_connection()
        cursor = conn.cursor()

        if deck_id:
            # Update existing deck
            cursor.execute(
                """
                UPDATE decks
                SET name = ?, description = ?, format = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """,
                (name, description, format_name, deck_id),
            )
            set_tile_image(cursor, "decks", deck_id, image_url)

            # Delete existing deck cards
            cursor.execute("DELETE FROM deck_cards WHERE deck_id = ?", (deck_id,))
        else:
            # Create new deck
            cursor.execute(
                """
                INSERT INTO decks (name, description, format) VALUES (?, ?, ?)
            """,
                (name, description, format_name),
            )
            deck_id = cursor.lastrowid
            set_tile_image(cursor, "decks", deck_id, image_url)

        upload = request.files.get("image_file")
        if upload and upload.filename:
            saved_url = save_deck_image(upload, deck_id, name)
            if saved_url:
                image_url = saved_url
                set_tile_image(cursor, "decks", deck_id, image_url)

        # Insert main deck cards
        for card in main_deck:
            cursor.execute(
                """
                INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard)
                VALUES (?, ?, ?, FALSE)
            """,
                (deck_id, card["name"], card["quantity"]),
            )

        # Insert sideboard cards
        for card in sideboard:
            cursor.execute(
                """
                INSERT INTO deck_cards (deck_id, card_name, quantity, is_sideboard)
                VALUES (?, ?, ?, TRUE)
            """,
                (deck_id, card["name"], card["quantity"]),
            )

        conn.commit()
        conn.close()

        action = "updated" if data.get("deck_id") else "created"
        return jsonify(
            {
                "success": True,
                "message": f"Deck {action} successfully",
                "deck_id": deck_id,
                "missing_cards": missing_cards,
            }
        )

    except ScryfallRateLimited as e:
        return rate_limited_response(e)
    except Exception as e:
        return jsonify({"success": False, "message": f"Error saving deck: {str(e)}"})
