"""Collection overhaul ticket 05: the "By ⌄ <perspective>" table on /collection.

Seam: the Flask test client. Assertions are the rendered rows, their links and
what those links list on /collection/owned.
"""

import html as html_lib
import re

import pytest


@pytest.fixture
def world(seed, sample_data):
    """sample_data plus a basic land and a multicolor mythic.

    Pool: Ember Bolt (Instant, R, common, 3 + 1 foil, $1.75), Steel Guardian
    (Artifact Creature, colorless, rare, 1, $3.00), Tide Caller (Creature, U,
    uncommon, 2, $3.00), Forest (Basic Land, G, common, 2, $2.00) and Storm
    Captain (Creature, UR, mythic, 1, $1.00).
    """
    forest = seed.card(
        "Forest",
        set_code="tst",
        collector_number="80",
        type_line="Basic Land — Forest",
        color_identity=["G"],
        rarity="common",
    )
    storm = seed.card(
        "Storm Captain",
        set_code="xyz",
        collector_number="9",
        type_line="Creature — Human Wizard",
        colors=["U", "R"],
        color_identity=["U", "R"],
        rarity="mythic",
    )
    seed.quantity(forest, 2)
    seed.quantity(storm, 1)
    sample_data.card_ids.update(forest=forest, storm=storm)
    return sample_data


def _rows(page):
    """``(key, name, cards, value, href)`` of each table row, in order."""
    table = page.split('id="setsTable"', 1)[1].split("</table>", 1)[0]
    body = table.split("<tbody>", 1)[1]
    found = []
    for tr in re.findall(r"<tr(.*?)</tr>", body, re.S):
        key = re.search(r'data-row-key="([^"]*)"', tr).group(1)
        name = re.search(r"<strong>([^<]+)</strong>", tr).group(1)
        cells = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        href = re.search(r'data-href="([^"]+)"', tr)
        found.append(
            (
                key,
                html_lib.unescape(name),
                re.sub(r"\s+", " ", cells[2]).strip() if len(cells) == 4 else None,
                cells[-1].strip(),
                html_lib.unescape(href.group(1)) if href else None,
            )
        )
    return found


def _headers(page):
    thead = page.split('id="setsTable"', 1)[1].split("</thead>", 1)[0]
    return [
        " ".join(re.sub(r"<[^>]+>", " ", h).split())
        for h in re.findall(r"<th[^>]*>(.*?)</th>", thead, re.S)
    ]


def _owned_names(client, href):
    page = client.get(href).get_data(as_text=True)
    grid = page.split('id="ownedCards"', 1)[1] if 'id="ownedCards"' in page else ""
    return sorted(html_lib.unescape(n) for n in re.findall(r'data-card-name="([^"]+)"', grid))


def test_default_perspective_is_set_with_its_columns(client, world):
    page = client.get("/collection").get_data(as_text=True)

    assert _headers(page)[1:4] == ["Set", "Released", "Owned · most owned ▾"]
    assert 'data-perspective="set"' in page
    # Most copies first: Test Set has 4 + 1 + 2, Other Set 2 + 1.
    assert [row[0] for row in _rows(page)] == ["tst", "xyz"]


def test_unknown_perspective_falls_back_to_set(client, world):
    page = client.get("/collection?by=price").get_data(as_text=True)
    assert 'data-perspective="set"' in page


def test_set_rows_open_the_owned_page_for_that_set(client, world):
    rows = _rows(client.get("/collection").get_data(as_text=True))
    href = dict((key, href) for key, _, _, _, href in rows)["xyz"]

    assert href == "/collection/owned?set=xyz"
    assert _owned_names(client, href) == ["Storm Captain", "Tide Caller"]


def test_rarity_perspective(client, world):
    page = client.get("/collection?by=rarity").get_data(as_text=True)

    assert _headers(page) == ["", "Rarity", "Cards", "Value"]
    assert [(k, n, c, v) for k, n, c, v, _ in _rows(page)] == [
        ("common", "Common", "1 unique · 4 cards", "$1.75"),
        ("uncommon", "Uncommon", "1 unique · 2 cards", "$3.00"),
        ("rare", "Rare", "1 unique · 1 cards", "$3.00"),
        ("mythic", "Mythic", "1 unique · 1 cards", "$1.00"),
        ("land", "Land", "1 unique · 2 cards", "$2.00"),
    ]
    assert "mc-rarity-dot mc-rarity-mythic" in page
    assert "Basic lands count as Land" in page


def test_rarity_rows_open_the_matching_owned_cards(client, world):
    hrefs = {
        key: href
        for key, _, _, _, href in _rows(client.get("/collection?by=rarity").get_data(as_text=True))
    }

    assert hrefs["mythic"] == "/collection/owned?rarity=mythic"
    assert _owned_names(client, hrefs["mythic"]) == ["Storm Captain"]
    assert _owned_names(client, hrefs["common"]) == ["Ember Bolt", "Forest"]
    assert hrefs["land"] == "/collection/owned?type=Basic+Land"
    assert _owned_names(client, hrefs["land"]) == ["Forest"]


def test_card_type_perspective_counts_a_card_in_each_type(client, world):
    page = client.get("/collection?by=type").get_data(as_text=True)

    assert _headers(page) == ["", "Card type", "Cards", "Value"]
    assert [(k, c, v) for k, _, c, v, _ in _rows(page)] == [
        ("Artifact", "1 unique · 1 cards", "$3.00"),
        ("Creature", "3 unique · 4 cards", "$7.00"),
        ("Instant", "1 unique · 4 cards", "$1.75"),
        ("Land", "1 unique · 2 cards", "$2.00"),
    ]
    assert "counts in each of its types" in page
    hrefs = {key: href for key, _, _, _, href in _rows(page)}
    assert _owned_names(client, hrefs["Creature"]) == [
        "Steel Guardian",
        "Storm Captain",
        "Tide Caller",
    ]


def test_other_card_type_row_has_no_link(client, seed, world):
    scheme = seed.card("Grand Scheme", set_code="tst", collector_number="81", type_line="Scheme")
    seed.quantity(scheme, 1)

    rows = _rows(client.get("/collection?by=type").get_data(as_text=True))

    assert rows[-1][0] == "Other"
    assert rows[-1][4] is None


def test_color_identity_perspective_one_row_per_exact_combination(client, world):
    page = client.get("/collection?by=color").get_data(as_text=True)

    assert _headers(page) == ["", "Color identity", "Cards", "Value"]
    assert [(k, n, c) for k, n, c, _, _ in _rows(page)] == [
        ("", "Colorless", "1 unique · 1 cards"),
        ("U", "Blue", "1 unique · 2 cards"),
        ("R", "Red", "1 unique · 4 cards"),
        ("G", "Green", "1 unique · 2 cards"),
        ("UR", "Izzet", "1 unique · 1 cards"),
    ]
    assert 'class="mc-mana mc-nowrap"' in page


def test_color_rows_open_exactly_that_identity(client, world):
    hrefs = {
        key: href
        for key, _, _, _, href in _rows(client.get("/collection?by=color").get_data(as_text=True))
    }

    assert hrefs["UR"] == "/collection/owned?colors=U,R&color_mode=exact"
    assert _owned_names(client, hrefs["UR"]) == ["Storm Captain"]
    assert _owned_names(client, hrefs["U"]) == ["Tide Caller"]  # not the U/R Storm Captain
    assert hrefs[""] == "/collection/owned?colors=C&color_mode=exact"
    assert _owned_names(client, hrefs[""]) == ["Steel Guardian"]


def test_perspective_dropdown_links_every_perspective(client, world):
    page = client.get("/collection?by=rarity").get_data(as_text=True)
    menu = page.split('aria-labelledby="perspectivePicker"', 1)[1].split("</ul>", 1)[0]

    links = re.findall(r'href="([^"]+)">([^<]+)</a>', menu)
    assert links == [
        ("/collection", "Set"),
        ("/collection?by=rarity", "Rarity"),
        ("/collection?by=type", "Card type"),
        ("/collection?by=color", "Color identity"),
    ]
    assert 'id="perspectivePicker"' in page and ">Rarity</button>" in page
    assert 'class="dropdown-item active"' in menu


def test_dropdown_keeps_view_all_binders(client, world):
    page = client.get("/collection?by=type&binders=all").get_data(as_text=True)
    menu = page.split('aria-labelledby="perspectivePicker"', 1)[1].split("</ul>", 1)[0]
    assert "/collection?by=color&amp;binders=all" in menu


def test_empty_collection_has_no_table(client):
    page = client.get("/collection?by=color").get_data(as_text=True)
    assert 'id="setsTable"' not in page


def test_another_users_pool_does_not_show_in_any_perspective(client, seed, world):
    client.login_as(seed.user("intruder"))
    for by in ("set", "rarity", "type", "color"):
        page = client.get(f"/collection?by={by}").get_data(as_text=True)
        assert 'id="setsTable"' not in page, by
