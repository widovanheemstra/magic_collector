# Every page is fully server-rendered within 200 ms

Status: **accepted** (2027-01-01).

Opening a deck, the deck builder or the advanced search took 2.2–2.5 s. The browser waited for the first byte and the app seemed to hang. The cause was one slow query (the set picker's per-set correlated subquery, ticket `page-performance/01`), not work the browser did. We decided that **every page answers with its full content, results included, within 200 ms of server time on a real database**, and that we reach this by keeping the server work fast, **not** by hiding slow work behind loading UI.

## Decision

- **Budget:** 200 ms server time per page request (Flask handler plus template), measured on a copy of a real `magic_collector.db` with `scripts/profile_pages.py`. The budget applies to every page, not only the three that were slow.
- **Shape:** pages stay fully server-rendered, as today. The first screen contains the results. The deck builder's view arrives in its `|tojson` block (ADR 0009). No spinners, skeleton screens or "load the results after the page" fetches are added to make a slow page look fast.
- **When a page goes over budget:** first fix the query or the computation (query shape, indexes, fewer round trips). Move work out of the first response only when it cannot be made fast, and then record that exception here.
- **Guarding:** CI does not run timing tests, because they are flaky. A page that breaks the budget is found with the profiling script. A specific slow query that was fixed gets a test on its query plan (for example, no `CORRELATED` subquery) so it cannot return.

## Considered Options

- **Async loading (page shell first, results fetched after):** rejected. The slow part was one query that became 10 ms when rewritten. Loading UI would have added scripts, states and a second request for every page, while the user still waits for the same slow work.
- **Timing assertions in the test suite:** rejected as flaky across machines and CI runners. Query-plan assertions test the actual cause instead.
