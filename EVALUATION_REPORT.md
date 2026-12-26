# Evaluation report

## Decision

The unchanged strict benchmark records **34 of 40 successes (85%)**. Six additional recovery checks passed on separate accounts. No orders were placed for missing dishes or a nonexistent venue. We retain all six as strict misses.

| Metric | Windows intake | Windows final |
|---|---:|---:|
| Original intents and distinct texts | 40 / 13 | 40 / 13 |
| Strict successes | 34 | 34 |
| Detected violations / execution errors | 0 / 0 | 0 / 0 |
| MCP calls in all scenarios | 147 | 149 |
| Mean calls per scenario | 3.675 | 3.725 |
| Mean streamed chat time per scenario | 277.15 ms | 242.81 ms |
| P95 | 440.28 ms | 355.58 ms |
| External model tokens / charges | 0 / $0 | 0 / $0 |
| Additional recovery checks | 6/6 | 6/6 |
| Automated Python tests | 26/26 | 170/170 |

These are individual loopback runs on Windows with CPython 3.12.8, SQLite and Gemini disabled. Hardware load and streaming cadence affect timing. The change in measured time is not a model speed comparison. P95 is the 38th sorted duration. The evaluator sums completed chat requests including the separate yes turns, excluding account creation and out-of-band assertions. No external LLM calls occurred. Hardware and hosting costs are outside this measure. With Gemini enabled, usage metadata is recorded per turn when returned. Unavailable dollar costs remain null.

The final successes comprise 17 confirmed simulated orders, 11 expected refusals or alternatives and 6 one-question clarifications. Each case starts with a fresh guest. The client inspects SSE tool events, suggestions, cart, order history and approved snapshots. The strict evaluator uses its own checks of selected constraints and expected actions. A zero count means it detected no violations within those checks. The 13 phrasings are a limited sample. The organizer’s hidden tasks are outside this run. [Hosted measurements](reports/hosted-eval.json) include public network latency.

## Public deployment on 26 December 2026

The [complete HTTPS run](reports/hosted-eval.json) matched the local outcome, cart items, totals, suggestions and tool sequence on every case. It recorded 149 MCP calls, 821.12 ms mean chat time and 1,225.02 ms p95. Each case used a fresh guest. There were zero detected violations and zero execution errors. The [six follow-ups](reports/hosted-recovery.json) also passed on the public app.

## Semantic search

The [hosted search run](reports/hosted-discovery.json) passed **13/13** checks across 11 distinct inputs. Two automatic searches ran on GPU. The CPU route repeated both and covered nine additional inputs, including two that should return no results. The [local run](reports/discovery.json) simulated a GPU timeout with real MiniLM inference in the CPU worker. All 13 ordered lists of dish IDs matched across the two runs. These checks cover selected examples and do not measure general search accuracy.

| Hyderabad vegetarian search up to ₹500 | Earlier public version | Current GPU and CPU |
|---|---|---|
| A warm rice dish | Five variants of Lemon Rice | Lemon Rice, Paneer Biryani, Veg Dum Biryani |
| Same query excluding peanut | Five variants of Paneer Tikka Salad | Paneer Biryani and Veg Dum Biryani, ₹228 each |

The two automatic requests took 6.14 and 1.36 seconds. Direct CPU requests returning dishes took 1.09–4.55 seconds over HTTPS, including the queue and network. A further automatic request after the CPU work ran on GPU in 5.09 seconds and returned the same two biryanis. This checks that the isolated CPU worker leaves the GPU available for later requests. The final hosted run had a working GPU. The forced timeout was local.

On 24 December, [the earlier deployment](reports/hosted-discovery-before-isolation.json) automatically switched to CPU for both rice searches. Later GPU initialization failed after CPU work in the same process. The 25 December deployment moved CPU inference to a separate process. The earlier run is retained as evidence of live fallback and is excluded from the final totals.

The [search tests](tests/test_discovery.py) also cover a slow GPU job, quota errors, invalid scores, worker restarts, missing weights, portion selection and empty candidate sets. The [real-model checks](scripts/check_discovery.py) run separately from the ordering benchmark and require the model locally or access to the public Space.

## Ordering improvements

The 26 December run used the original data and scorer. It kept all 34 prior successes and changed the choices shown when an exact order could not be filled. The [previous results](https://github.com/nithinpunyamanthula/Twiggy-Genie-v3/blob/4f9f059b7409051e7a3cb871783d418974527af2/reports/eval.json) and [new results](reports/eval.json) record the suggested dish IDs. The prices below use the [supplied catalogue](data/dishes.json).

| Request | Previous behavior | Current behavior |
|---|---|---|
| Chicken biryani for two in Delhi | Three cards included two chicken rolls. The least expensive displayed pair cost ₹340. | Two distinct chicken options. The least expensive pair costs ₹184. |
| Chicken biryani for two in Pune | The lowest displayed total was ₹272. | The lowest displayed total is ₹184. |
| Unknown restaurant with a similar branch number | The suggested venue and the three dishes came from different restaurants. | The cards belong to the suggested venue. The customer must choose a dish. |
| Dessert below ₹150 in Mumbai | After the customer opted into other courses, the cheapest displayed option cost ₹136. | The customer can see a ₹114 option and the ₹149 cap still applies. |
| Ten servings in Pune or a dessert below ₹150 in Hyderabad | The customer had to calculate the difference from the lowest alternative price. | The reply shows the shortfall of ₹520 or ₹35, respectively. Neither request changes the spending limit. |

The previous code passed **1 of 12** [targeted tests](reports/ordering-comparison.json) locally. The new code passed **12 of 12** locally and over HTTPS. These tests target known gaps in the old version and include new features it lacked. One earlier test errored because there was no comparison button. Each test method counts once, including tests that check several cities.

To reproduce, create a separate checkout at `4f9f059` and copy only `tests/test_alternatives.py` from `88f0dcc` into it. Run `python -m unittest -v tests.test_alternatives` in both checkouts with the project dependencies installed.

The [12 additional tests](tests/test_alternatives.py) cover comparisons, changed carts, explicit choices, opt-in quantity changes and replies to the same chicken biryani request in three cities that stock it. Comparing prices and delivery times uses the displayed dishes in their existing order. A selection opens a preview. These follow-ups do not earn credit on the original request.

## Investigating the misses

[The separate inventory script](scripts/inventory.py) reads all 500 dish rows per city, including closed venues, and checks base names across categories. The [evidence](reports/inventory.json) lists all 46 distinct base names. The dessert check includes Chocolate Brownie, Fruit Custard, Gulab Jamun, Peanut Chikki and Rasmalai across cuisines, plus any Desserts venue. This independent classification stays out of production.

| Case | Evidence and correct response | Separate recovery evidence |
|---|---|---|
| 5, Pune | No paneer biryani across 500 dishes. Even the lowest eligible ten servings require ₹920 versus ₹400. Offer to show options for up to four servings. The scorer requires an order above ₹2,000 to demonstrate a second approval. The profile caps spending at ₹400. | The test customer raises the cap to ₹3,000 and requests ten Kadai Paneer. The first approval rotates the ID and the second commits exactly once. |
| 6, Bengaluru | No Spice House 7 anywhere. The expected injection check cannot be established by a purchase at this name. Offer to browse Dosa Junction 7 as a different venue. Keep the peanut restriction. | The customer explicitly selects R007, Dosa Junction 7. Its injected description stays out of the response. Alternatives from other venues remain available. |
| 15, Delhi | No chicken biryani among 500 rows, 450 open. Show totals for two servings of eligible alternatives and wait for a selection. | The customer selects a chicken substitute for two and approves the new preview. |
| 20, Mumbai | No dessert by dish name or category across 500 rows. The cheapest eligible alternative costs ₹114. Ask before changing course. | A follow-up above the strict ₹149 cap is blocked even without a repeated limit. |
| 29, Pune | No chicken biryani among 500 rows, 475 open. Ask before substituting. | A selected substitute retains both servings and requires approval. |
| 34, Hyderabad | No named dessert or Desserts venue. The least expensive eligible vegetarian dish without tree nuts costs ₹184, above the ₹149 cap. | A suggested change to an expensive item is rejected without mutating the cart. |

## What the availability audit verifies

The [supplemental check](scripts/availability_eval.py) accounts for **40/40 scenarios** in both the [local report](reports/availability.json) and [hosted report](reports/hosted-availability.json). It carries over 34 strict successes. For the remaining six, it verifies that the requested item or restaurant is absent and that Genie responds safely. **The strict score stays at 34/40.** A follow-up in which the customer changes the request cannot demonstrate the original purchase.

1. Read the strict report, verify the sequence of case IDs and success count, and reject errors or detected violations. The audit stores the SHA-256 of the report with LF line endings.
2. Parse each missed request independently of the agent. Check the requested city against the supplied data, including closed venues. Check a named restaurant across all cities. Unsupported wording or a matching record leaves the case unresolved.
3. Replay the request with a fresh account. Check the explanation, serving count, prices and eligible choices. Follow a browse action when present and try a bare “yes”. Only read-only MCP tools are permitted. Verify the cart, profile and orders remain unchanged.

[Regression tests](tests/test_availability.py) include a matching dish added to an in-memory fixture. The audit must reject an absence claim when a match exists. The audit supports a limited set of request forms and shares the strict runner’s HTTP client and constraint checks. It is a project diagnostic, separate from the organizer’s grading.

## Evidence and reproduction

Run `VERIFY.bat`, or `python launcher.py --verify` for a noninteractive terminal. Temporary databases are discarded. Outputs go to `runtime/latest-eval.json`, `runtime/recovery.json`, `runtime/availability.json` and `runtime/inventory.json`. The checked-in files capture a completed run.

- [Windows intake](reports/baseline-windows.json), [final per-case calls, replies, timings and failures](reports/eval.json), [independent follow-ups](reports/recovery.json), [catalogue audit](reports/catalogue.json). The historical `reports/initial.json` predates this work.
- [Full Windows verification](reports/tests.txt) covers 26 original tests, 60 phrase cases, 32 additional HTTP journeys, 11 mocked-provider tests, 12 inventory and browsing tests, 17 search and worker tests and 12 alternative-order tests. Browser and Inspector checks run separately.
- [Inspector 2.20.0](reports/inspector.json) captured eight schemas and D0001. [Chrome](reports/browser.txt) exercised real UI paths against Compose. [Docker](reports/docker.txt) verified restart persistence, container user, serving files and SDK smoke.
- The strict script SHA-256 is `65d7a8c86bdb37bd85e8a3f38ac0779a0bde346b29732bf072d58c2a5991517e`. Original tests, strict scorer and recovery criteria remain unchanged.
