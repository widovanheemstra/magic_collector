# Scryfall and Wizards of the Coast terms that apply to magic_collector

Retrieved: 2026-12-28. Sources are listed at the end. Quotes are verbatim; everything else is a summary.

> **Status: binding.** Decision D14 (2026-12-28): magic_collector must comply with these terms. The requirements that follow from them are C1–C14 in [`proposal.md` §2.4](../../.scratch/restructure-and-harden/proposal.md). This file is the source; the proposal is the checklist.
>
> This is a summary for planning, not legal advice. The terms can change. Read the sources yourself before the app goes public.

## 1. Which terms apply

| Source | Applies to us? | Why |
| :--- | :--- | :--- |
| **Scryfall API documentation** — "Use of Scryfall Data and Images", "Required Headers", "Rate Limits" | **Yes, now** (also for local use) | The app calls `api.scryfall.com` and shows Scryfall data and images. |
| **Wizards of the Coast Fan Content Policy** (last updated 15 Nov 2017) | **Yes, when we publish or host** | The app shows Wizards IP (card names, text, images, mana symbols). Scryfall provides its data "as part of" this policy. |
| **Scryfall Terms of Service** | **Mostly no** | They cover scryfall.com accounts, chat rooms and posted content. Only "You may not place undue burden on Scryfall through the use of automated means" matters to us. The rate limits cover that. |

## 2. Scryfall API rules

### 2.1 Required headers

> "All HTTP requests to api.scryfall.com must include a User-Agent header and an Accept header."
>
> "Your User-Agent header must be accurate to your usage context. If you are running a script or app, the header should be the name of your application, such as MTGExampleApp/1.0 or the current relevant version. Do not allow HTTP libraries to choose the header for you."

### 2.2 Rate limits

> "/cards/search — 2/second (500ms)
> /cards/named — 2/second (500ms)
> /cards/random — 2/second (500ms)
> /cards/collection — 2/second (500ms)
> /cards/manifest — 10/minute (6,000ms)
> All other methods — 10/second (100ms)"
>
> "The direct file origins located at *.scryfall.io do not have rate limits."
>
> "Receiving an HTTP 429 response will result in your access being limited for 30 seconds. Continuing to overload the API after this point may result in a temporary or permanent ban of your application."
>
> "It is not acceptable to ignore HTTP 429 responses."

### 2.3 Caching and bulk data

> "We encourage you to cache the data you download from Scryfall or process it locally in your own system, at least for 24 hours."
>
> "If you need to rapidly look up card names, prices, or resolve a large number of card images, you must use the bulk data files."
>
> "We only update prices for cards once per day. Fetching card data more frequently than 24 hours will not yield new prices."

### 2.4 Use of Scryfall data

> "Scryfall provides our card data and image database free of charge for the primary purpose of creating additional Magic software, performing research, or creating community content […]"
>
> - "You may not use Scryfall logos or use the Scryfall name in a way that implies Scryfall has endorsed you, your work, or your product."
> - "You may not “paywall” access to Scryfall data."
> - "You may not require anyone to make payments, take surveys, agree to subscriptions, rate your content, join chat servers, or follow channels in exchange for access to Scryfall data."
> - "If you have an account system, end-users should be able to access card data anonymously or with free accounts."
> - "You may not use Scryfall data to create new games, or to imply the information and images are from any other game besides Magic: The Gathering."
> - "You may not simply repackage, republish, or proxy Scryfall data. Your software must create additional value for end-users."

### 2.5 Use of Scryfall images

> - "Do not cover, crop, or clip off the copyright or artist name on card images."
> - "Do not distort, skew, or stretch card images."
> - "Do not blur, sharpen, desaturate, or color-shift card images."
> - "Do not add your own watermarks, stamps, or logos to card images."
> - "Do not place card images in a way that implies someone other than Wizards of the Coast created the card or that it is from another game besides Magic: The Gathering."
> - "When using the art_crop, list the artist name and copyright elsewhere in the same interface presenting the art crop, or use the full card image elsewhere in the same interface. Users should be able to identify the artist and source of the image somehow."
>
> "Repeated mishandling or misrepresentation of data or images in your project may result in Scryfall restricting or blocking your API access."

Scryfall also states that it does not review or approve individual projects: developers must read the documentation and terms and decide for themselves whether their use complies.

## 3. Wizards of the Coast Fan Content Policy

**What it covers.** Any creation based on or with Wizards IP. "The key is that it is your creation."

**Free access.**
> "You can’t require payments, surveys, downloads, subscriptions, or email registration to access your Fan Content"
>
> "Your Fan Content must be free for others (including Wizards) to view, access, share, and use without paying you anything"

**Money.** Sponsorships, ad revenue and donations are allowed "so long as it doesn’t interfere with the Community’s access to your Fan Content." You may not sell or license the fan content: "You can’t sell or license your Fan Content to any third parties for any type of compensation".

**Logos and trademarks.**
> "Don’t use Wizards’ logos and trademarks."
>
> "You cannot incorporate Wizards patents, game mechanics […] logos, or trademarks into your Fan Content without our prior written permission."

**No implied endorsement.**
> "Make it clear that your Fan Content is not endorsed or sponsored by Wizards"

**Required disclaimer** (exact wording, with our title filled in):
> "[Title of your Fan Content] is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC."

**Revocation.**
> "We have the right to stop or restrict your use of Wizards’ IP at any time" […] "you must immediately take down your Fan Content"

The policy has no specific rules for apps or digital tools.

## 4. What this means for magic_collector

### 4.1 Problems in the current code (apply now, also locally)

| # | Rule | Current code | Fix (phase) |
| :- | :--- | :--- | :--- |
| T1 | `/cards/collection` max 2 requests/second | `update_collection_prices` waits **0.1 s** between batches (`app.py:1802`), so up to 10 requests/second. `sync_missing_cards_from_scryfall` (`app.py:4449`) uses the same endpoint. | Shared rate limiter per endpoint in `integrations/scryfall.py`: 500 ms for search/named/collection, 100 ms for others (phase 2). |
| T2 | `/cards/search` max 2 requests/second | `get_cards_by_set` follows `next_page` with **no pause** (`app.py:760-771`). | Same rate limiter (phase 2). |
| T3 | You must not ignore HTTP 429 | No 429 handling anywhere. | Back off on 429 (wait at least 30 s, honour `Retry-After` if sent), stop the batch, and report it to the user (phase 2). |
| T4 | User-Agent and Accept are required | `load_bulk_cards.py` calls `/sets` and `/bulk-data` **without headers** (`load_bulk_cards.py:26,71`). | Fixed by making the bulk loader use the shared client (phase 2). Set the User-Agent to the real app name and version, e.g. `MagicCollector/<version from pyproject>`. |
| T5 | Prices change once a day; cache at least 24 h; use bulk data for many lookups | Price refresh can be run any time, for the whole collection, through `/cards/collection`. | Store `prices_updated_at`; skip cards refreshed in the last 24 h. For large collections (or online, for all users), refresh prices from the daily bulk file in a scheduled job, not per user click (phase 2, then phase 7). |

### 4.2 Points to handle before publishing or hosting

| # | Rule | Situation | Proposal |
| :- | :--- | :--- | :--- |
| T6 | Fan Content disclaimer | No disclaimer anywhere in the UI. | Add the exact disclaimer to the footer in `base.html`, and to the README. Add a short line that card data and images come from Scryfall, and that prices are estimates without guarantee. |
| T7 | No email registration / no paywall for fan content; Scryfall: card data must be accessible anonymously or with free accounts | Online, we plan user accounts (Q1). | **Card, set and search pages stay public without login.** Accounts are free and only needed for personal data (collection, binders, decks). No paid tier that gates card data. Shared items (later) are viewable without login. This also fits the "share things" idea. |
| T8 | Don't use Wizards' logos and trademarks; don't imply endorsement | The project name contains "Magic". The themes are named after the set "Kaldheim". | **Decided (D13): the names stay.** A search of US trademark records found registrations for "MAGIC THE GATHERING" and claims to "MAGIC (& design)" (the stylised logo), but no plain word mark for "Magic" alone (see sources). Rules that still apply: write the name in plain text, never in the Magic: The Gathering logo style or font; no Wizards logos, Planeswalker symbol or set symbols as our branding; show the disclaimer (T6) and a clear "not affiliated with or endorsed by Wizards of the Coast" line. |
| T9 | Don't republish Scryfall data or Wizards images | `static/group_gallery/` has **45 full card images (all 744 × 1039) committed to git** (since commit `cd4460f`). **The GitHub repo is public and these images are already pushed** to `origin/master` and `origin/feature/updates-and-features`, so they are being redistributed now. | Remove the card images from the working tree now. Removing them from the git history needs a history rewrite and a force push to GitHub, which you must decide on (proposal Q8). Requirement: C10. Generate tile images at runtime from Scryfall's image URLs, or let users pick a card as a tile and link to its Scryfall image. |
| T10 | Don't crop/alter card images; credit the artist for art crops | `selection_add_to_deck` uses `art_crop` as a deck tile (`app.py:2976`). CSS crops some images: `.mc-head-cover` is a 44 × 44 `object-fit: cover` (`static/css/app.css:550`), which cuts off the artist and copyright line of a full card image. | Where an art crop is shown, show "Illustrated by <artist> · © Wizards of the Coast" in the same view. Review CSS for cropping, stretching or colour filters on full card images. Add these rules to `docs/dev/frontend.md`. |
| T11 | Software must add value; no simple proxy | The app adds collection, binders and deck building, so it adds value. But `/api/card_by_name` and similar JSON endpoints, if public, could work as a proxy of Scryfall data. | Public JSON endpoints only return what the UI needs, with rate limits (S12). No general open card-data API. |
| T12 | Scryfall can block us; Wizards can revoke | Online, one bad client can get the server's IP blocked for all users. | Server-side rate limiter for all Scryfall calls (T1–T3), and the scheduled bulk-data job instead of per-user API calls. |

### 4.3 Not covered by these terms, but relevant online

User accounts mean we store personal data (at least an email address or username and a password hash). If you host in the EU or have EU users, the **GDPR** applies: a privacy policy, a legal basis, account deletion and data export, and a data-processing agreement with the hosting provider. Add this to the hosting phase (phase 7) and to `docs/user/hosting.md`.

## Sources

- Trademark records (summary from a web search, 2026-12-28): "MAGIC THE GATHERING" registrations, e.g. https://trademarks.justia.com/870/20/magic-the-87020910.html and https://uspto.report/TM/88049038; a 2026 Wizards complaint (W.D. Wash. 2:26-cv-04617) that claims "MAGIC (& design)": https://settlementinsight.com/documents/wawd/2-26-cv-04617/complaint-dkt-1.pdf

- Scryfall API documentation, overview, "Required Headers" and "Use of Scryfall Data and Images": https://scryfall.com/docs/api
- Scryfall rate limits and caching: https://scryfall.com/docs/api/rate-limits
- Scryfall card imagery: https://scryfall.com/docs/api/images
- Scryfall Terms of Service: https://scryfall.com/docs/terms
- Wizards of the Coast Fan Content Policy: https://company.wizards.com/en/legal/fancontentpolicy
