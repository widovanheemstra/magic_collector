"""Deck rules: format expectations, playability warnings, grouping and the mana curve."""

from collections.abc import Callable, Container, Iterable, Mapping, Sequence
from typing import Literal, NamedTuple, TypedDict

from magic_collector.domain.card_names import normalize_card_name
from magic_collector.domain.decklist import DeckLine
from magic_collector.domain.jsonfields import parse_json_or_none
from magic_collector.domain.mana import COLOR_NAME_BY_LETTER, COLOR_ORDER

DECK_FORMAT_ORDER = [
    "standard",
    "pioneer",
    "modern",
    "legacy",
    "vintage",
    "commander",
    "pauper",
    "brawl",
    "historic",
    "timeless",
    "alchemy",
    "explorer",
    "gladiator",
    "oathbreaker",
    "premodern",
    "predh",
    "penny",
    "duel",
    "oldschool",
    "future",
    "draft",
    "sealed",
    "standardbrawl",
    "paupercommander",
]


class FormatExpectation(NamedTuple):
    """How many main-deck cards a format expects: exactly `count`, or at least `count`."""

    kind: Literal["exact", "min"]
    cards: int


_FORMAT_EXPECTATIONS: dict[str, FormatExpectation] = {
    **dict.fromkeys(
        (
            "standard",
            "pioneer",
            "modern",
            "legacy",
            "vintage",
            "pauper",
            "historic",
            "timeless",
            "alchemy",
            "explorer",
            "gladiator",
            "premodern",
            "penny",
            "duel",
            "oldschool",
            "future",
        ),
        FormatExpectation("min", 60),
    ),
    **dict.fromkeys(("draft", "sealed"), FormatExpectation("min", 40)),
    **dict.fromkeys(("commander", "predh", "paupercommander"), FormatExpectation("exact", 100)),
    **dict.fromkeys(("brawl", "standardbrawl", "oathbreaker"), FormatExpectation("exact", 60)),
}

DECK_TYPE_PLURAL = {
    "Creature": "Creatures",
    "Planeswalker": "Planeswalkers",
    "Battle": "Battles",
    "Instant": "Instants",
    "Sorcery": "Sorceries",
    "Artifact": "Artifacts",
    "Enchantment": "Enchantments",
    "Land": "Lands",
    "Kindred": "Kindreds",
    "Tribal": "Tribals",
    "Phenomenon": "Phenomena",
    "Conspiracy": "Conspiracies",
}
DECK_TYPE_ORDER = [
    "Creatures",
    "Planeswalkers",
    "Battles",
    "Instants",
    "Sorceries",
    "Artifacts",
    "Enchantments",
    "Lands",
    "Other",
]

# Grouping modes offered by the deck builder, in the order they are listed in
# the UI. `type` is the default; unknown values fall back to it.
DECK_GROUP_MODES = ["type", "color", "cmc", "name"]
DECK_GROUP_LABELS = {
    "type": "Type",
    "color": "Color",
    "cmc": "Mana value",
    "name": "Card name",
}
MULTICOLOUR_TITLE = "Multicoloured"
COLOURLESS_TITLE = "Colourless"
UNKNOWN_TITLE = "Unknown"


class CardDetails(TypedDict):
    """The best printing's details of a card name, for a deck row."""

    name: str | None
    type_line: str | None
    mana_cost: str | None
    cmc: float
    price: float | None
    image: str | None
    colors: list[str]


class DeckRow(TypedDict):
    """One deck builder row: a card name in one zone, with details and ownership."""

    name: str | None
    quantity: int
    is_sideboard: bool
    type_line: str
    mana_cost: str
    cmc: float
    price: float | None
    image: str | None
    colors: list[str]
    in_collection: int
    fully_owned: bool
    missing: bool


class DeckGroup(TypedDict):
    """A titled group of deck rows (by type, colour, mana value or name)."""

    title: str
    rows: list[DeckRow]


class CurveBucket(TypedDict):
    """One bar of the mana curve."""

    label: str
    count: int
    pct: int


class CardInfoEntry(TypedDict):
    """Legality and identity facts of a card name, merged over its printings."""

    legalities: dict[str, str]
    color_identity: list[str]
    type_line: str


CardInfo = dict[str, CardInfoEntry]
Row = DeckRow


def order_formats(formats: Iterable[str]) -> list[str]:
    """Order format keys: the well-known ones first in their usual order, then the rest."""
    found = set(formats)
    ordered = [f for f in DECK_FORMAT_ORDER if f in found]
    ordered.extend(sorted(f for f in found if f not in DECK_FORMAT_ORDER))
    return ordered


def format_display_name(fmt: str) -> str:
    """Human-readable format name: 'paupercommander' stays, 'old_school' becomes 'Old School'."""
    return fmt.replace("_", " ").title()


def format_expectation(fmt: str) -> FormatExpectation | None:
    """The main-deck size a format expects, or None if the format is unknown."""
    return _FORMAT_EXPECTATIONS.get(fmt)


def is_legendary_creature(type_line: str | None) -> bool:
    """True when a type line names a legendary creature."""
    lowered = (type_line or "").lower()
    return "legendary" in lowered and "creature" in lowered


def build_card_info(rows: Iterable[tuple[str, str | None, str | None, str | None]]) -> CardInfo:
    """Merge (name, legalities, color_identity, type_line) rows into one entry per name.

    Several printings of a card may exist; their legalities are merged and the
    first printing's colour identity and type line win.
    """
    card_info: CardInfo = {}
    for name, legalities, color_identity, type_line in rows:
        info = card_info.setdefault(
            name,
            {
                "legalities": {},
                "color_identity": parse_json_or_none(color_identity) or [],
                "type_line": type_line or "",
            },
        )
        parsed_legalities = parse_json_or_none(legalities) or {}
        if isinstance(parsed_legalities, dict):
            info["legalities"].update(
                {str(fmt): str(status) for fmt, status in parsed_legalities.items()}
            )
    return card_info


def deck_warnings(
    format_name: str | None,
    main_cards: Sequence[DeckLine] | Sequence[DeckRow],
    side_cards: Sequence[DeckLine] | Sequence[DeckRow],
    card_info: CardInfo,
) -> list[str]:
    """Non-blocking playability warnings for a deck in its selected format.

    `main_cards`/`side_cards` are deck rows (normalized card names) and
    `card_info` comes from `build_card_info`. The Commander identity check
    treats the first legendary creature in the main deck as the commander.
    """
    fmt = (format_name or "").strip().lower()
    if not fmt:
        return []
    label = format_display_name(fmt)
    warnings: list[str] = []

    names = sorted({r["name"] for r in [*main_cards, *side_cards] if r["name"]})
    banned = []
    for name in names:
        info = card_info.get(name)
        if not info:
            continue
        if str(info["legalities"].get(fmt, "")).lower() == "banned":
            banned.append(name)
    if banned:
        warnings.append(f"Banned in {label}: " + ", ".join(banned))

    main_total = sum(r["quantity"] for r in main_cards)
    expectation = format_expectation(fmt)
    if expectation:
        kind, count = expectation.kind, expectation.cards
        if kind == "exact" and main_total != count:
            warnings.append(
                f"{label} decks need exactly {count} cards (this deck has {main_total})."
            )
        elif kind == "min" and main_total < count:
            warnings.append(
                f"{label} decks need at least {count} cards (this deck has {main_total})."
            )

    if fmt == "commander":
        commander = next(
            (
                r["name"]
                for r in main_cards
                if r["name"]
                and r["name"] in card_info
                and is_legendary_creature(card_info[r["name"]]["type_line"])
            ),
            None,
        )
        if commander:
            cmd_identity = set(card_info[commander]["color_identity"])
            outside = []
            seen = set()
            for r in main_cards:
                name = r["name"]
                if not name or name in seen:
                    continue
                seen.add(name)
                entry = card_info.get(name)
                identity = set(entry["color_identity"]) if entry else set()
                if not identity.issubset(cmd_identity):
                    outside.append(name)
            if outside:
                identity_label = "".join(sorted(cmd_identity)) or "colorless"
                warnings.append(
                    f"Outside the commander's color identity ({identity_label}): "
                    + ", ".join(outside)
                )

    return warnings


def _deck_row_sort_key(r: Row) -> tuple[str, float]:
    return ((r["name"] or "").lower(), r.get("cmc") or 0)


def _finish_groups(
    buckets: dict[str, list[Row]],
    titles: Sequence[str],
    key: Callable[[Row], tuple[str, float] | str] = _deck_row_sort_key,
) -> list[DeckGroup]:
    """Turn {title: rows} into the ordered [{'title', 'rows'}] list for the template.

    Follows `titles`, then appends any leftover buckets in order.
    """
    ordered: list[DeckGroup] = []
    seen = set()
    for title in titles:
        if title in buckets:
            ordered.append({"title": title, "rows": sorted(buckets[title], key=key)})
            seen.add(title)
    for title, rs in buckets.items():
        if title not in seen:
            ordered.append({"title": title, "rows": sorted(rs, key=key)})
    return ordered


def group_deck_rows_by_type(rows: Iterable[Row]) -> list[DeckGroup]:
    """Group deck rows by the first type word (Creature -> Creatures, ...)."""
    buckets: dict[str, list[Row]] = {}
    for r in rows:
        first = (r["type_line"] or "Unknown").split(" ")[0]
        title = DECK_TYPE_PLURAL.get(first, first + "s")
        buckets.setdefault(title, []).append(r)
    return _finish_groups(buckets, DECK_TYPE_ORDER, key=lambda r: (r["name"] or "").lower())


def _group_deck_rows_by_color(rows: Iterable[Row]) -> list[DeckGroup]:
    """Single colours in WUBRG order, then Multicoloured, Colourless, Unknown.

    Cards the local database has no data for land in Unknown: their colours
    simply are not known here.
    """
    buckets: dict[str, list[Row]] = {}
    for r in rows:
        letters = [c for c in COLOR_ORDER if c in (r.get("colors") or [])]
        if r.get("missing"):
            title = UNKNOWN_TITLE
        elif len(letters) > 1:
            title = MULTICOLOUR_TITLE
        elif len(letters) == 1:
            title = COLOR_NAME_BY_LETTER[letters[0]]
        else:
            title = COLOURLESS_TITLE
        buckets.setdefault(title, []).append(r)
    titles = [COLOR_NAME_BY_LETTER[c] for c in COLOR_ORDER]
    titles += [MULTICOLOUR_TITLE, COLOURLESS_TITLE, UNKNOWN_TITLE]
    return _finish_groups(buckets, titles)


def _group_deck_rows_by_cmc(rows: Iterable[Row]) -> list[DeckGroup]:
    """Mana value buckets 0..7+; cards unknown locally land in Unknown."""
    buckets: dict[str, list[Row]] = {}
    for r in rows:
        if r.get("missing"):
            title = UNKNOWN_TITLE
        else:
            cmc = int(r.get("cmc") or 0)
            title = f"Mana value {cmc}" if cmc < 7 else "Mana value 7+"
        buckets.setdefault(title, []).append(r)
    titles = [f"Mana value {i}" for i in range(7)] + ["Mana value 7+", UNKNOWN_TITLE]
    return _finish_groups(buckets, titles)


def _group_deck_rows_by_name(rows: Iterable[Row]) -> list[DeckGroup]:
    """Alphabetical buckets by first letter; anything else goes to '#'.

    Cards unknown locally are still grouped by the name typed into the deck.
    """
    buckets: dict[str, list[Row]] = {}
    for r in rows:
        first = (r["name"] or "")[:1].upper()
        title = first if first.isalpha() else "#"
        buckets.setdefault(title, []).append(r)
    titles = [chr(ord("A") + i) for i in range(26)] + ["#"]
    return _finish_groups(buckets, titles)


def group_deck_rows(rows: Iterable[Row], mode: str = "type") -> list[DeckGroup]:
    """Group deck rows for the builder list. mode: type | color | cmc | name."""
    if mode == "color":
        return _group_deck_rows_by_color(rows)
    if mode == "cmc":
        return _group_deck_rows_by_cmc(rows)
    if mode == "name":
        return _group_deck_rows_by_name(rows)
    return group_deck_rows_by_type(rows)


def color_letters_from_identities(identities: Iterable[str | None]) -> str:
    """Distinct WUBRG letters across colour-identity JSON blobs, in WUBRG order."""
    letters = set()
    for ci in identities:
        for c in parse_json_or_none(ci) or []:
            if c in COLOR_ORDER:
                letters.add(c)
    return "".join(sorted(letters, key=COLOR_ORDER.index))


def deck_curve(rows: Iterable[Row]) -> list[CurveBucket]:
    """Mana curve buckets (0..7+) weighted by quantity; main deck only."""
    counts: dict[str, int] = {}
    for r in rows:
        if r["is_sideboard"]:
            continue
        bucket = "7+" if (r["cmc"] or 0) > 7 else str(int(r["cmc"] or 0))
        counts[bucket] = counts.get(bucket, 0) + r["quantity"]
    if not counts:
        return []
    top = max(counts.values())
    return [
        {"label": b, "count": counts[b], "pct": round(counts[b] / top * 100)}
        for b in ["0", "1", "2", "3", "4", "5", "6", "7+"]
        if b in counts
    ]


OwnStatus = Literal["owned", "partial", "missing", "not_found"]


class DeckOwnership(TypedDict):
    """How much of a deck the owner has (checklist 4.2, fixed per the 4.5 decision)."""

    owned_copies: int
    total_copies: int
    pct: float
    short: list[str]
    not_found: list[str]
    status: dict[str, OwnStatus]


def deck_ownership(rows: Iterable[Row]) -> DeckOwnership:
    """Ownership of a deck, per card name across both zones.

    A card is owned when the collection has at least as many copies as the deck
    holds in total (main deck and sideboard together).

    Args:
        rows: Deck rows with ``name``, ``quantity``, ``in_collection`` (copies
            owned of that name) and ``missing`` (not in the card catalog).

    Returns:
        Copies owned (capped per name at the copies needed) of all copies, the
        percentage, the known cards you own fewer copies of (``short``), the
        names not in the catalog (``not_found``), and a status per name, in
        first-seen order.
    """
    needed: dict[str, int] = {}
    owned: dict[str, int] = {}
    unknown: set[str] = set()
    for row in rows:
        name = row["name"]
        if not name:
            continue
        needed[name] = needed.get(name, 0) + row["quantity"]
        owned[name] = row["in_collection"]
        if row["missing"]:
            unknown.add(name)
    status: dict[str, OwnStatus] = {}
    for name, count in needed.items():
        if name in unknown:
            status[name] = "not_found"
        elif owned[name] >= count:
            status[name] = "owned"
        else:
            status[name] = "partial" if owned[name] > 0 else "missing"
    owned_copies = sum(min(owned[n], c) for n, c in needed.items() if n not in unknown)
    total = sum(needed.values())
    return {
        "owned_copies": owned_copies,
        "total_copies": total,
        "pct": owned_copies / total * 100 if total else 0,
        "short": [n for n, st in status.items() if st in ("partial", "missing")],
        "not_found": [n for n, st in status.items() if st == "not_found"],
        "status": status,
    }


def deck_preview(
    rows: Iterable[Row], fallback: str | None, *, cover_card: str | None = None
) -> str | None:
    """The builder's preview image: the cover's card, else the card with the most copies.

    Args:
        rows: Deck rows with ``name``, ``quantity`` and ``image``.
        fallback: The image to show when no row has one (the deck's cover).
        cover_card: The card the cover came from, if any. Its row's image comes first
            while the deck holds it and it has one.

    Returns:
        An image URL, or None.
    """
    by_copies = sorted(rows, key=lambda r: -r["quantity"])
    if cover_card:
        cover_image = next(
            (r["image"] for r in by_copies if r["name"] == cover_card and r["image"]), None
        )
        if cover_image:
            return cover_image
    return next((r["image"] for r in by_copies if r["image"]), fallback)


def _count(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def deck_checks(ownership: DeckOwnership, *, unique: int, colors: str) -> list[str]:
    """The builder's "Checks" lines: size, colours and ownership.

    Args:
        ownership: The deck's ownership (``deck_ownership``).
        unique: The number of distinct card names.
        colors: The deck's WUBRG colour letters, in order.

    Returns:
        "N cards · U unique", the colours, then "All cards owned" or how many
        cards are short in the collection and how many were not found (no
        ownership line for an empty deck).
    """
    lines = [
        f"{ownership['total_copies']} cards · {unique} unique",
        f"Colors: {' · '.join(colors)}" if colors else "Colorless deck",
    ]
    short, not_found = len(ownership["short"]), len(ownership["not_found"])
    if ownership["total_copies"] and not short and not not_found:
        lines.append("All cards owned")
    if short:
        lines.append(f"{_count(short, 'card')} short in your collection")
    if not_found:
        lines.append(f"{_count(not_found, 'card')} not found")
    return lines


UNTITLED_DECK_NAME = "Untitled deck"

#: The most copies one deck row holds; the request schemas use the same limit.
MAX_ROW_QUANTITY = 100_000


def added_quantity(current: int, copies: int) -> int:
    """The row's quantity after an add of ``copies``: never lower, never past the limit.

    Args:
        current: The row's quantity now (0 when the card has no row).
        copies: The copies added; fewer than 1 adds nothing.

    Returns:
        The new quantity, at most ``MAX_ROW_QUANTITY``.
    """
    return min(current + max(copies, 0), MAX_ROW_QUANTITY)


"""The name of a new deck until the user gives it one."""


def line_value(price: float | None, quantity: int) -> float:
    """The value of one deck row: price x copies, zero for a card without a price.

    Args:
        price: The card's price, or None when it has none.
        quantity: Copies in the row.

    Returns:
        The row's value.
    """
    return price * quantity if price else 0.0


def deck_value(
    card_totals: Iterable[tuple[str, int]], prices_by_name: Mapping[str, float | None]
) -> float:
    """Sum of price x quantity over (card name, quantity) pairs; unpriced cards count as zero."""
    return sum(
        (
            line_value(prices_by_name.get(card_name), quantity)
            for card_name, quantity in card_totals
        ),
        0.0,
    )


def merge_deck_entries(
    entries: Iterable[tuple[str, int, int | bool]],
) -> list[tuple[str | None, int, bool]]:
    """Normalize legacy "A-" deck names and merge duplicate (name, zone) entries.

    Entries are (card name, quantity, is_sideboard); the result keeps first-seen order.
    """
    totals: dict[tuple[str | None, bool], int] = {}
    for raw_name, quantity, is_sideboard in entries:
        key = (normalize_card_name(raw_name), bool(is_sideboard))
        totals[key] = totals.get(key, 0) + quantity
    return [(name, quantity, is_sideboard) for (name, is_sideboard), quantity in totals.items()]


def clean_deck_lines(
    lines: Iterable[tuple[str, int, int | bool]],
) -> list[tuple[str, int, bool]]:
    """The lines of an unsaved deck as the server keeps them.

    Names are normalized and duplicate (name, zone) lines merged, as for a stored
    deck; lines without a name or without copies are dropped.

    Args:
        lines: (card name, quantity, is_sideboard) lines.

    Returns:
        The cleaned lines, in first-seen order.
    """
    return [(name, q, side) for name, q, side in merge_deck_entries(lines) if name and q > 0]


def apply_card_change(
    lines: Iterable[tuple[str, int, int | bool]],
    name: str,
    quantity: int,
    is_sideboard: bool,
    *,
    move: bool,
    add: bool = False,
) -> list[tuple[str, int, bool]]:
    """Apply one row change to the card lines of an unsaved deck.

    The same rule ``services/decks.set_card`` applies to a stored deck: a
    quantity of 0 or less removes the row, any other quantity sets it (a new
    card gets a row at the end), and ``move`` also drops the card from the
    other zone. With ``add`` the copies go on top of the row instead
    (``added_quantity``) and ``move`` is not used; the request schema refuses
    that pair. Names are normalized and duplicate lines merged first; lines
    with no copies are dropped.

    Args:
        lines: The current (card name, quantity, is_sideboard) lines.
        name: The card the change is for.
        quantity: The row's new quantity, or the copies to add.
        is_sideboard: The zone of the row that changes.
        move: Whether the card moves here from the other zone.
        add: Whether ``quantity`` copies go on top of the row instead of replacing it.

    Returns:
        The new lines, in their old order.
    """
    rows = {(line_name, side): q for line_name, q, side in clean_deck_lines(lines)}
    key = (normalize_card_name(name) or "", is_sideboard)
    if add:
        new = added_quantity(rows.get(key, 0), quantity)
        if new > 0:
            rows[key] = new
    elif quantity <= 0:
        rows.pop(key, None)
    else:
        rows[key] = quantity
        if move:
            rows.pop((key[0], not is_sideboard), None)
    return [(card, q, side) for (card, side), q in rows.items()]


def build_deck_rows(
    entries: Iterable[tuple[str | None, int, bool]],
    best: Mapping[str | None, CardDetails],
    owner: Mapping[str | None, int],
    existing: Container[str | None],
) -> list[Row]:
    """Assemble the deck builder rows.

    Args:
        entries: Merged (name, quantity, is_sideboard) entries.
        best: Best-printing details by card name; names missing here get blank details.
        owner: Copies owned in the collection, by card name.
        existing: Card names that exist in the local cards table.

    Returns:
        One row per entry with details, ownership and a `missing` flag for unknown cards.
    """
    rows: list[Row] = []
    for name, quantity, is_sideboard in entries:
        info: CardDetails = best.get(
            name,
            {
                "name": name,
                "type_line": "",
                "mana_cost": "",
                "cmc": 0,
                "price": None,
                "image": None,
                "colors": [],
            },
        )
        owned = owner.get(name, 0)
        missing = name not in existing
        rows.append(
            {
                "name": name,
                "quantity": quantity,
                "is_sideboard": bool(is_sideboard),
                "type_line": info["type_line"] or "Unknown",
                "mana_cost": info["mana_cost"] or "",
                "cmc": info["cmc"] or 0,
                "price": info["price"],
                "image": info["image"],
                "colors": info["colors"],
                "in_collection": owned,
                "fully_owned": (not missing) and owned >= quantity,
                "missing": missing,
            }
        )
    return rows
