# Compliance with the Scryfall API rules and the Fan Content Policy

The app uses Scryfall data and images and shows Wizards of the Coast content, so the **Scryfall API rules** and the **Wizards Fan Content Policy** are **hard requirements**, not preferences. C1–C10 and C12 apply to local use as well, because the repository is public; C11, C13 and C14 apply once the site is online. We recorded them as requirements **C1–C14** and gave each one a check, so compliance cannot break silently. Spec decision D14: [spec](../../.scratch/restructure-and-harden/spec.md). Source terms and sources: [terms document](../../.scratch/restructure-and-harden/scryfall-and-wizards-terms.md).

## Requirements

| # | Requirement (short) | When |
| :- | :--- | :--- |
| C1 | All Scryfall calls go through one client module | now |
| C2 | Accurate `User-Agent` (`MagicCollector/<version>`) and `Accept` on every request | now |
| C3 | Per-endpoint rate limits (500 ms search/named/random/collection, 6 s manifest, 100 ms others) | now |
| C4 | HTTP 429: wait at least 30 s, limited retries, then a clear error | now |
| C5 | Cache at least 24 h; prices refresh at most once per 24 h per card | now |
| C6 | Large lookups use bulk data, not the API | now |
| C7 | Exact Fan Content disclaimer and Scryfall/price notice in every page footer and the README | now |
| C8 | Card images unaltered (no crop of artist or copyright, no stretch, filter or watermark) | now |
| C9 | Art crops show the artist and © Wizards in the same view | now |
| C10 | No Wizards card images or Scryfall data committed to the repo | now |
| C11 | Card, set and search pages free and public; free accounts only for personal data | online |
| C12 | Plain-text name; no Wizards or Scryfall logos or symbols as branding; no implied endorsement | now |
| C13 | No open card-data API or proxy; public JSON endpoints rate-limited | online |
| C14 | No selling or licensing of the content; ads or donations only without blocking access | online |

## How they are checked

- **By tests:** C1 (a test scans for `api.scryfall.com` outside the helper), C2–C4 (client tests with a fake transport and clock), C5 (a second refresh within 24 h makes no HTTP call), C7 (every page renders the exact disclaimer), C9 (art-crop tile renders the artist credit), C10 (a test fails if a card image is tracked under `static/`), C11 and C13 (anonymous and rate-limit tests once online).
- **By review:** C8 and C12 through the checklists in `docs/dev/compliance.md` and the PR template; C6 and C14 through documentation and an owner decision before any monetisation.
- **Every ticket** carries the acceptance line "Complies with C1–C14; no new violation introduced".

## Considered Options

- **Treat the terms as guidelines and fix issues when noticed.** Rejected: the first audit found violations that were live (direct API calls without headers, uncropped-art rules, committed card images). Scryfall can block the app's IP address, and Wizards can issue a takedown.
- **Check compliance only before going online.** Rejected: the repo is public today, so C1–C10 and C12 apply now.

## Consequences

- A takedown request from Wizards or a block from Scryfall is followed at once.
- The app shows card data only as Magic: The Gathering cards.
- Changing a requirement means changing this ADR, the spec table and its check together.
