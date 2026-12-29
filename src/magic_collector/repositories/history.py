"""Append-only history tables: legalities, keywords and prices per card."""


def save_legalities_history(cursor, card_id, legalities_data):
    """Save legalities history for a card"""
    if legalities_data and isinstance(legalities_data, dict):
        for format_name, status in legalities_data.items():
            cursor.execute(
                """
                INSERT INTO card_legalities_history (card_id, format_name, legality_status)
                VALUES (?, ?, ?)
            """,
                (card_id, format_name, status),
            )


def save_card_keywords(cursor, card_id, keywords):
    """Replace a card's keyword abilities in card_keywords."""
    if not card_id:
        return
    cursor.execute("DELETE FROM card_keywords WHERE card_id = ?", (card_id,))
    for keyword in keywords or []:
        name = str(keyword).strip()
        if name:
            cursor.execute(
                "INSERT OR IGNORE INTO card_keywords (card_id, keyword) VALUES (?, ?)",
                (card_id, name),
            )


def save_prices_history(cursor, card_id, prices_data):
    """Save prices history for a card"""
    if prices_data and isinstance(prices_data, dict):
        for price_type, price_value in prices_data.items():
            if price_value is not None:
                # Determine currency based on price type
                currency = (
                    "USD"
                    if "usd" in price_type.lower()
                    else "EUR"
                    if "eur" in price_type.lower()
                    else "TIX"
                    if "tix" in price_type.lower()
                    else "Unknown"
                )
                cursor.execute(
                    """
                    INSERT INTO card_prices_history (card_id, price_type, price_value, currency)
                    VALUES (?, ?, ?, ?)
                """,
                    (card_id, price_type, str(price_value), currency),
                )
