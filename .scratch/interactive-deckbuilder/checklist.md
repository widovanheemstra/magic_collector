# Deck builder: behaviour checklist

The acceptance checklist for the Svelte rebuild (tickets 04 to 08). It lists what the current builder does today: `deck_view.html` and `pages/deck-view.js`, plus the routes they call. Written for ticket 02 (2026-12-31).

- **Saved deck**: `/deck/<id>`. Every change goes to the server at once.
- **New deck**: `/deck/new`, an unsaved draft. The page keeps the rows itself (`draftCards`) and stores nothing until Save (`/api/deck/save_draft`). The page data has `id: null, is_new: true`.

Each item says how it is checked:
- **web**: a test in `tests/web/` (the file and test names are given). Short names point to `test_deck_builder.py`.
- **browser**: only a browser can check it (page script and DOM behaviour). Check these by hand at cut-over (ticket 08).

Items marked **BUG** are what the current builder does wrong today. They are reported, not fixed. The rebuild must decide whether to keep them or fix them; that decision is the owner's.

## 1. Page and header

| # | Behaviour | Saved | New | Check |
|---|---|---|---|---|
| 1.1 | The page shows breadcrumb, title, colour pips, meta line (`format · N cards · value`), cover image with artist credit | yes | yes (no cover) | web: `test_header_meta_line_shows_format_card_count_and_value`, `test_card_images.py::test_deck_from_selection_remembers_card_and_credits_artist` |
| 1.2 | The page-data block `deck-data` holds `id, is_new, name, description, format, image_url` | yes | yes (`id: null`) | web: `test_builder_page_renders_rows_with_name_zone_and_quantity`, `test_new_deck_page_data_has_no_id` |
| 1.3 | An unknown deck, or another user's deck, is 404 | yes | n/a | web: `test_decks.py::test_deck_view_unknown_deck_returns_404`, `test_ownership.py` |
| 1.4 | `/deck/new` stores nothing | n/a | yes | web: `test_decks.py::test_deck_new_is_an_unsaved_template_not_in_database` |
| 1.5 | Save status shows "Saved", "Unsaved changes" (saved deck) or "Not saved" (new deck) | yes | yes | browser (initial text: `test_decks.py::test_deck_new_is_an_unsaved_template_not_in_database`) |
| 1.6 | A `?missing=A\|B` banner names the cards a pasted list could not find | yes | n/a | web: `test_missing_cards_from_a_pasted_list_are_named_on_the_page` |

## 2. Deck list (middle column)

| # | Behaviour | Saved | New | Check |
|---|---|---|---|---|
| 2.1 | The Main and Sideboard tabs switch the visible panel; the labels show `Main · N` and `Sideboard · N` | yes | yes | web (labels): `test_builder_page_renders_rows_with_name_zone_and_quantity`; browser (switching) |
| 2.2 | A row shows quantity, name, mana symbols, and ownership ("Not found", "Owned", "Have N", "Missing") | yes | yes (draft rows: "Have N" or "Missing") | web (server rows): `test_rows_say_whether_you_own_the_card`; browser (draft rows) |
| 2.3 | Group by type, colour, mana value or name (`?group=`); an unknown mode falls back to type; the menu marks the active mode | yes | no (the links are `#`) | web: `test_main_deck_rows_are_grouped_under_the_modes_titles` (type, mana value, name), `test_builder_page_groups_rows_by_the_chosen_mode`, `test_an_unknown_group_mode_falls_back_to_type`; colour grouping: `tests/domain/` |
| 2.4 | **+ / −** sets the row quantity (minimum 0). Saved deck: `POST /deck/<id>/cards` and the answer's totals. New deck: the draft. | yes | yes | web: `test_setting_a_quantity_replaces_the_rows_quantity`; browser |
| 2.5 | **−** to 0 or **×** removes the row; the totals and warnings refresh | yes | yes | web: `test_quantity_zero_removes_the_row`; browser |
| 2.6 | **⇄** moves the card to the other zone with its quantity: the destination row is set, the source row deleted. Saved deck: the page then reloads. | yes | yes (re-render) | web: `test_moving_a_card_sets_the_destination_and_drops_the_source`; browser |
| 2.7 | After each change on a saved deck, the warnings list refreshes (`GET /api/deck/<id>/warnings`) and the deck is marked unsaved | yes | n/a | web: `test_decks.py::test_warnings_api_previews_format_without_saving`; browser |
| 2.8 | A failed change shows the server's message in an alert; a network error reloads the page (steppers) or alerts "Move failed" / "Remove failed" / "Add failed" | yes | n/a | web (messages): `test_an_invalid_card_change_is_refused_with_a_field_error`, `test_a_card_scryfall_does_not_know_is_refused_and_not_stored`, `test_decks.py::test_deck_add_card_reports_scryfall_rate_limit_not_missing_card`; browser |
| 2.9 | The first card added with art becomes the deck cover when the deck has none | yes | at save | web: `test_the_first_card_with_art_becomes_the_deck_cover` |
| 2.11 | **BUG** (minor): after a change on a saved deck only the tab labels update; the header meta line (`N cards · value`) stays stale until a reload, and the answer's `value` is not used (`formatMoney` in the script is dead code) | yes | n/a | browser |
| 2.10 | **BUG**: on a saved deck, adding from search and **⇄** call `markDirty()` and then `location.reload()`. The leave-page guard is dirty, so the browser asks "Leave site?" | yes | n/a | browser (not checked; found by reading) |

## 3. Add cards (left column)

| # | Behaviour | Saved | New | Check |
|---|---|---|---|---|
| 3.1 | Typing 2+ characters searches after 180 ms (`GET /api/card_search?q=&scope=`); fewer clears the results | yes | yes | web: `test_card_search_needs_two_characters`; browser (debounce) |
| 3.2 | The scope buttons: Owned first (default), Owned only, All. Switching scope searches again | yes | yes | web: `test_card_search_lists_owned_cards_first_by_default`, `test_card_search_owned_only_leaves_out_cards_you_do_not_own`, `test_card_search_all_lists_every_match_by_name`, `test_card_search_refuses_an_unknown_scope`; browser (buttons) |
| 3.3 | A result shows a thumbnail, name, mana symbols, "Have N" or "Missing", and **+ Main** / **+ Side** | yes | yes | web (fields): `test_card_search_lists_owned_cards_first_by_default`; browser |
| 3.4 | **+ Main** / **+ Side** adds 1 copy. Saved deck: `POST /deck/<id>/cards` (quantity 1, which *sets* the row to 1), then reload. New deck: the draft row is set to 1 | yes | yes | web: `test_adding_a_new_card_creates_its_row_and_answers_the_zone_totals`; browser |
| 3.5 | "No matches." / "Search failed." messages | yes | yes | browser |
| 3.6 | **BUG**: the card-name autocomplete (`<datalist id="deckCardList">`) stays empty. The page asks `/api/card_names` without `q`, which answers no names | yes | yes | web: `test_card_names_without_a_query_answer_no_names` |
| 3.7 | Advanced search modal: the shared advanced-search form; submit runs `GET /api/deck_advanced_search`; "N results · via <engine>"; cards with image, type line, oracle text, abilities and **+ Main / + Side**; Reset clears the results | yes | yes | web: `test_decks.py::test_deck_advanced_search_*`, `test_input_validation.py`; browser (reset, add) |

Note on 3.4 (**possible BUG**, the owner decides): **+ Main** for a card that is already in the main deck sets its row to 1 (`quantity: 1`), on a saved deck and in a draft. It does not add one copy, so 4 copies become 1. `test_setting_a_quantity_replaces_the_rows_quantity` pins the server rule (the quantity is set, not added).

## 4. Right column

| # | Behaviour | Saved | New | Check |
|---|---|---|---|---|
| 4.1 | A preview image (the card with the most copies, else the cover), with the hover popup | yes | yes | web: `test_preview_is_the_image_of_the_card_with_most_copies`; browser (popup) |
| 4.2 | Ownership: "N / M owned" (copies owned, capped at each row's quantity), a progress bar, "Missing N: <names>" for card names **not in the card catalog**; **Show missing only** hides every row except those ("Show all" to undo) | yes | no | web: `test_right_column_counts_owned_copies_names_unknown_cards_and_checks`; browser (toggle) |
| 4.3 | The mana curve (main deck only, by mana value 0 to 7+, weighted by copies) and the "Checks" list (`N cards · U unique`, colours, missing count) | yes | yes | web: `test_mana_curve_counts_main_deck_copies_by_mana_value`, `test_right_column_counts_owned_copies_names_unknown_cards_and_checks` |
| 4.4 | The Warnings block (banned cards, count, colour identity) is hidden when empty, and refreshed after changes | yes | no | web: `test_decks.py::test_banned_card_warning_is_shown` and the other warning tests, `test_warnings_of_an_unknown_deck_answer_404_with_no_warnings`; browser (refresh) |
| 4.5 | **BUG**: "missing" means *not in the card catalog*, but the page says "missing from your collection", "Every card is in your collection." and "All cards owned". A deck of known cards that you own only partly (2 / 4 owned) still says that every card is owned | yes | n/a | web: `test_right_column_calls_a_deck_of_known_cards_fully_owned_even_when_it_is_not` |

## 5. Header actions

| # | Behaviour | Saved | New | Check |
|---|---|---|---|---|
| 5.1 | Click or Enter/Space on the title: inline rename. Enter or blur keeps the new name, Escape cancels; an empty or unchanged name keeps the old one. The new name shows in the title and `document.title`, and the deck is marked unsaved (stored at Save) | yes | yes | web: `test_decks.py::test_deck_title_is_click_to_edit_and_rename_endpoint_saves`; browser |
| 5.2 | **Save deck**. New deck: `POST /api/deck/save_draft` (name, description, format, image_url, cards); lines are merged by name and zone; quantity 0 is dropped; unknown cards are dropped and reported; a blank name becomes "Untitled deck"; then the URL becomes `/deck/<id>` (replaceState) and the page acts as a saved deck. Saved deck: `POST /api/deck/<id>/rename` when a rename is pending, then "Saved" | yes | yes | web: `test_decks.py::test_save_draft_endpoint_persists_new_deck_and_cards`, `test_saving_a_draft_merges_lines_drops_unknown_cards_and_reports_them`, `test_saving_a_draft_refuses_malformed_card_lines`, `test_tile_uploads.py`; browser (URL, state) |
| 5.3 | **Export list**: downloads `<deck-name>.txt` with `// <name>`, `// Main deck`, `// Sideboard` and `N Name` lines from the shown rows; with no rows, an alert | yes | yes | browser |
| 5.4 | Leave-page guard: navigating away (SPA link or reload) with unsaved work shows Save deck / Cancel / Drop; a new deck always counts as unsaved | yes | yes | web (markup): `test_decks.py::test_deck_builder_registers_leave_guard_with_save_cancel_neglect`; browser |

## 6. Deck menu (⋯)

| # | Behaviour | Saved | New | Check |
|---|---|---|---|---|
| 6.1 | **Edit deck** modal: name (required), description, format (stored legalities), cover URL or upload. Saved deck: `POST /update_deck` header-only (cards kept), then the page opens again (SPA navigation to `/deck/<id>`). New deck: kept in the draft, and the meta line shows `format · 0 cards` | yes | yes | web: `test_the_edit_modal_saves_the_header_and_keeps_the_cards`, `test_the_edit_modal_refuses_a_blank_name`, `test_updating_an_unknown_deck_is_404`, `test_decks.py` (format options), `test_tile_uploads.py`, `test_uploads.py`; browser |
| 6.2 | Changing the format in the Edit modal previews its warnings (`GET /api/deck/<id>/warnings?format=`) without saving; nothing on a new deck | yes | no | web: `test_decks.py::test_warnings_api_previews_format_without_saving`; browser |
| 6.3 | **Paste list** modal: main and sideboard text areas, `N Name` per line, the set code and number are ignored. New deck: parsed in the page into the draft (`//` lines skipped, `(SET) 123` stripped) | n/a | yes | browser |
| 6.4 | **BUG**: Paste list on a saved deck always fails with "Invalid name: Field required". The form sends only the two text areas (no `deck_id`, no `name`). With both, `/update_deck` replaces the cards and reports unknown names, then the page goes to `/deck/<id>?missing=...` | yes | n/a | web: `test_the_paste_form_as_the_page_sends_it_is_refused`, `test_a_pasted_list_replaces_the_cards_and_reports_unknown_names`, `test_decks.py::test_pasted_decklist_reports_scryfall_rate_limit_not_missing_card` |
| 6.5 | **Add deck to collection**: `POST /deck/<id>/add_to_collection`, then go to the "Deck: <name>" binder (`/collection/<group_id>`); a new deck gets the alert "Save the deck first…"; an empty deck is refused | yes | alert | web: `test_single_pool.py::test_adding_deck_to_collection_writes_pool_and_binder_membership`, `test_adding_an_empty_deck_to_the_collection_is_refused`, `test_adding_an_unknown_deck_to_the_collection_is_404`; browser |
| 6.6 | **Empty deck** (with confirm modal). Saved deck: `POST /deck/<id>/clear`, then the page opens again (SPA navigation). New deck: the draft is emptied | yes | yes | web: `test_emptying_a_deck_removes_its_cards_and_keeps_the_deck`, `test_emptying_an_unknown_deck_is_404`; browser |
| 6.7 | **Delete deck** (with confirm modal). Saved deck: `POST /delete_deck`, then `/decks`. New deck: straight to `/decks` (the guard is released) | yes | yes | web: `test_deleting_a_deck_removes_it_and_its_cards`, `test_deleting_without_a_valid_deck_id_is_refused`, `test_ownership.py::test_deleting_a_missing_deck_or_binder_succeeds_without_changes`; browser |

## 7. Security rules that carry over

| # | Behaviour | Check |
|---|---|---|
| 7.1 | Every builder route needs a login | web: `test_accounts.py` |
| 7.2 | Another user's deck id answers like a missing deck and changes nothing | web: `test_ownership.py` |
| 7.3 | Every write the builder makes is refused without the CSRF token, and nothing changes | web: `test_every_builder_write_needs_the_csrf_token` |
| 7.4 | No inline JavaScript in the page | web: `test_no_inline_js.py` |
| 7.5 | Cover uploads only through `storage/uploads.py`; an `/uploads/` URL must already be one of the user's own | web: `test_tile_uploads.py`, `test_uploads.py` |

## Routes the builder calls

| Route | Used by | Tests |
|---|---|---|
| `GET /deck/<id>`, `GET /deck/new` | the page | `test_deck_builder.py`, `test_decks.py`, `test_ownership.py` |
| `POST /deck/<id>/cards` | steppers, move, remove, add from search | `test_deck_builder.py`, `test_decks.py`, `test_deck_scryfall_locking.py`, `test_ownership.py` |
| `GET /api/deck/<id>/warnings[?format=]` | warnings refresh, format preview | `test_decks.py`, `test_deck_builder.py`, `test_ownership.py` |
| `GET /api/card_search` | add-search panel | `test_deck_builder.py`, `test_tile_card_picker.py`, `test_a_prefix_cards.py` |
| `GET /api/card_names` | autocomplete (empty, 3.6) | `test_deck_builder.py`, `test_a_prefix_cards.py`, `test_input_validation.py` |
| `GET /api/deck_advanced_search` | advanced search modal | `test_decks.py`, `test_input_validation.py` |
| `POST /api/deck/<id>/rename` | Save after an inline rename | `test_decks.py`, `test_ownership.py`, `test_deck_builder.py` (CSRF) |
| `POST /api/deck/save_draft` | Save on a new deck | `test_decks.py`, `test_deck_builder.py`, `test_tile_uploads.py`, `test_deck_scryfall_locking.py` |
| `POST /update_deck` | Edit modal, Paste list | `test_deck_builder.py`, `test_decks.py`, `test_tile_uploads.py`, `test_uploads.py`, `test_ownership.py` |
| `POST /deck/<id>/add_to_collection` | Add deck to collection | `test_single_pool.py`, `test_deck_builder.py`, `test_ownership.py` |
| `POST /deck/<id>/clear` | Empty deck | `test_deck_builder.py`, `test_ownership.py` |
| `POST /delete_deck` | Delete deck | `test_deck_builder.py`, `test_ownership.py`, `test_tile_uploads.py` |

## Owner decisions for the rebuild

Taken during tickets 05 to 07 (2026-12-31). The new builder follows these instead of the old behaviour:

| Item | Decision |
|---|---|
| 2.10, 2.11 | **Fixed.** No reload after a change; the header line, tabs and rows follow the server's answer. |
| 1.5, 2.7, 5.1, 5.2, 5.4 | **A saved deck is never unsaved.** Card changes and the inline rename are stored at once (`/api/deck/<id>/rename` on Enter or blur), the status says "Saved", there is no Save button, and the leave guard only guards a new deck. |
| 2.8 | **Errors inline.** The server's message (or "Change failed, try again." on a network error) shows in a status line above the list; no `alert()`, no reload. |
| 3.4 | **Adds one copy** (ticket 06). **+ Main** / **+ Side** add 1 to the row (4 → 5) or start it at 1, on a saved and a new deck, and the deck updates in place with no reload. Sent as `add: true` on `POST /deck/<id>/cards` and `/api/deck/draft_view`. |
| 3.6 | **Fixed** (ticket 06). The autocomplete asks `/api/card_names?q=<typed text>`, so it offers names. |
| 4.2, 4.5 | **Fixed** (ticket 07). Ownership counts per card name across both zones: a card is owned when you have at least as many copies as the deck holds in total. "Missing N: names" lists the known cards you own fewer copies of; cards not in the catalog are named separately as "Not found". **Show missing only** shows every row that is not fully owned. "All cards owned" only when every copy is owned. |
| 6.4 | **Fixed** (ticket 07). **Paste list** replaces the deck's cards, on a saved and a new deck alike; the server parses the text (`/update_deck`, and `/api/deck/draft_view` for a new deck) and unknown names are reported inline. |
| 6.1, 6.4, 6.6 | **Update in place** (ticket 07). After Edit deck, Paste list or Empty deck the server's answer carries the builder view, and the page does not reopen. |
| 2.3, 4.2, 4.4 on a new deck | **Shown** (ticket 07). A new deck gets grouping, ownership and warnings too, from `draft_view`. Alerts (export with no cards, add to collection before Save) become inline messages, as decided for 2.8. |
| 4.1 (addition) | **Preview follows the hovered row** (owner request after ticket 07). Hovering a card row shows that card in the preview; leaving the rows, or a row with no full card image (an unknown card), shows the main card again. Each row carries its full card image (`DeckBuilderRow.image`; the front face of a double-faced card; never an art crop). Browser: `check_07.py`. |
| 6.8 (addition) | **A card as the cover** (owner request after ticket 08). **★** on a row of a saved deck makes that card's art (the best printing's art crop, with its artist credit) the deck cover, stored at once with no reload; the current cover's ★ is pressed. Owner addition: the cover's card is then the default preview (shown whenever no row is hovered), ahead of the card with the most copies (`deck_rules.deck_preview`; web: `test_the_cover_card_is_the_default_preview`). Refused inline for a card without an image; no ★ on a new deck (no cover before Save) or on a card not in the catalog. Web: `test_deck_builder_view.py` (`test_a_card_of_the_deck_becomes_its_cover_*` and the refusals), `test_tile_uploads.py::test_a_card_cover_replacing_an_upload_removes_the_file`, CSRF and ownership lists. Browser: `check_cover.py`. |

## After cut-over (ticket 08)

`/deck/<id>` and `/deck/new` render the Svelte builder; `deck_view.html`, `pages/deck-view.js` and the `/builder` routes are gone. Every browser item above passed in `browser-check/check_04.py` to `check_07.py` on the real routes, run by `check_08.py` (2026-12-31). Tests named in the tables above that read the old page's HTML were renamed or replaced:

| Old test | Now |
|---|---|
| `test_new_deck_builder.py` (the file) | `test_deck_builder_view.py` |
| `test_builder_page_renders_rows_with_name_zone_and_quantity`, `test_header_meta_line_shows_format_card_count_and_value` | `test_deck_builder_view.py::test_saved_deck_view_lists_both_zones_with_quantities_prices_and_totals` (the meta line and mana symbols themselves: `check_04.py`) |
| `test_new_deck_page_data_has_no_id`, `test_decks.py::test_deck_new_is_an_unsaved_template_not_in_database` | `test_new_deck_view_is_an_empty_unsaved_deck_and_stores_nothing` |
| `test_builder_page_groups_rows_by_the_chosen_mode`, `test_main_deck_rows_are_grouped_under_the_modes_titles`, `test_an_unknown_group_mode_falls_back_to_type` | `test_the_view_groups_each_zone_for_every_mode`, `test_the_page_options_have_the_formats_group_modes_and_missing_cards`, `test_deck_builder_view.py::test_an_unknown_group_mode_falls_back_to_type` |
| `test_rows_say_whether_you_own_the_card` | `test_rows_say_how_many_you_own_and_whether_that_is_enough` |
| `test_missing_cards_from_a_pasted_list_are_named_on_the_page` | `test_the_page_options_have_the_formats_group_modes_and_missing_cards` |
| `test_right_column_counts_owned_copies_names_unknown_cards_and_checks`, `test_right_column_calls_a_deck_of_known_cards_fully_owned_even_when_it_is_not` (4.5, fixed) | `test_the_ownership_block_counts_copies_and_names_short_and_unknown_cards`, `test_a_deck_you_fully_own_says_so` |
| `test_mana_curve_counts_main_deck_copies_by_mana_value`, `test_preview_is_the_image_of_the_card_with_most_copies` | `test_the_view_has_the_curve_preview_colours_and_header` |
| `test_the_paste_form_as_the_page_sends_it_is_refused` (6.4, fixed) | `test_a_paste_without_a_deck_name_is_refused` |
| `test_decks.py::test_deck_title_is_click_to_edit_and_rename_endpoint_saves` | `test_decks.py::test_the_rename_endpoint_saves_the_inline_title` (the title itself: `check_05.py`) |
| `test_decks.py::test_format_dropdown_selects_matching_stored_format_case_insensitively` | `test_decks.py::test_format_choices_match_a_stored_format_case_insensitively` (the selection: `check_07.py`) |
| `test_decks.py::test_deck_advanced_search_results_render_as_larger_tiles` | `check_06.py` (3.7) |
| `test_decks.py` warning tests (`test_banned_card_warning_is_shown`, ...) | same names; they read the view's `warnings` |
