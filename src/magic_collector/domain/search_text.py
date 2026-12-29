"""Shared text normalization for symbol-aware card-text search.

Used by the Flask app's SQLite search so the
stored normalized text and the search query canonicalize mana symbols the same
way.
"""

import re

MANA_SYMBOL_RE = re.compile(r"\{([^{}]+)\}")


def normalize_search_text(text: object) -> str:
    """Normalize text for matching, including symbol-aware card text.

    Both the query and the stored oracle text pass through this, so ``{R}``
    and ``{r}`` match, hybrid symbols match regardless of component order
    (``{W/U}`` == ``{U/W}``), and line breaks/extra whitespace collapse.
    """
    if not text:
        return ""
    value = str(text).lower()

    def canonical_symbol(match: re.Match[str]) -> str:
        parts = [part.strip() for part in match.group(1).split("/") if part.strip()]
        return "{" + "/".join(sorted(parts)) + "}"

    value = MANA_SYMBOL_RE.sub(canonical_symbol, value)
    return re.sub(r"\s+", " ", value).strip()
