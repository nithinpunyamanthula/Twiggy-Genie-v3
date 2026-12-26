# Twiggy Genie v3

An AI food-ordering simulator for the India AI Open, Round 2. Tell Genie your diet, ingredient exclusions, delivery window and budget. Review the exact cart before approving. Follow the simulated delivery in chat or Orders.

**[Open the live demo](https://nithinpunyamanthula-twiggy-genie-v3.hf.space/)** · [Semantic search](https://nithinpunyamanthula-twiggy-genie-v3.hf.space/discover/) · [API docs](https://nithinpunyamanthula-twiggy-genie-v3.hf.space/docs) · [MCP setup](MCP_SETUP.md) · [CI results](https://github.com/nithinpunyamanthula/Twiggy-Genie-v3/actions)

The free [Hugging Face Space](https://huggingface.co/spaces/nithinpunyamanthula/Twiggy-Genie-v3) can sleep after inactivity. Allow time for startup. The local database resets on restart. Use fictional details and a disposable password. All orders are simulated.

## Setup and test logins

Clone [the public repository](https://github.com/nithinpunyamanthula/Twiggy-Genie-v3) and open its root in a terminal. Use Python 3.12. Run `python launcher.py --no-browser` and open the printed URL. A source checkout installs pinned dependencies from PyPI on first launch. The React build is included. No environment variables are required. See [.env.example](.env.example) for overrides.

**Windows** · Double-click [START.bat](START.bat). The usual URL is [127.0.0.1:8001](http://127.0.0.1:8001/). No API key, GPU, Node installation or Docker service is required for the packaged app with 64-bit Python 3.12. See [START_HERE](START_HERE.md) for prerequisites and troubleshooting.

**Guest access** · Open a fresh private window to start with an isolated vegetarian guest in Hyderabad. No password is needed. To test registration, open Account, select **New here? Create an account**, enter a unique fictional email and a disposable password, sign out, then sign in again with those details. Guest and registered carts are separate. Use fictional details only. For scripted tests, mint a new bearer using the [evaluation interface](#evaluation-interface).

![Twiggy Genie on desktop](docs/desktop.png)

[Mobile dark mode](docs/mobile-dark.png) · [Order review](docs/review.png) · [Four-minute demo](DEMO_SCRIPT.md) · [Judge questions](INTERVIEW_QUESTIONS.md)

## Try the guardrails

1. Select the delivery city. Set Bengaluru, vegetarian, peanut and ₹500. Leave the coordinates blank.
2. Send “Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I’m vegetarian.” The local planner selects D2114, Mysore Masala Dosa (Regular), ₹272, spice 4/5 and 19 minutes. The dish has no listed peanut. The menu cannot establish kitchen cross-contact.
3. Expand the MCP trace. Send “Make it two.” ₹544 exceeds the effective ₹299 limit. The cart stays at one serving, and a plain yes after the blocked edit cannot spend the old preview.
4. Select Review order, verify the total and approve. Follow the simulated states, or cancel before preparation. No money moves.

## Compare alternatives

Set **Delhi**, **non-vegetarian** and **₹500**. Ask for “chicken biryani for two”. The Delhi menu has no chicken biryani, so Genie shows two different chicken dishes with totals for both servings. Select **Compare price and delivery**, then say “I'll take the cheapest one”. Check that the preview matches the same dish, quantity and price. Only a separate confirmation places the order.

For a quantity example, try “order four paneer biryanis” in Hyderabad with a ₹500 vegetarian budget. Genie offers to show the same dish for two. Neither changing the search nor comparing the results adds anything to the cart. [Before and after](EVALUATION_REPORT.md#ordering-improvements) · [Regression tests](tests/test_alternatives.py)

## Feature status

| Component | Implementation |
|---|---|
| Commerce | FastAPI, Pydantic and SQLite. Account registration, Argon2id passwords, expiring sessions, delivery preferences, catalogue filters, versioned single-restaurant carts and order history. |
| MCP | Official Python SDK, stateless Streamable HTTP at `/mcp`. Every request uses bearer authentication. Eight typed tools expose commerce to Genie and other clients. |
| Agent | A state machine, English and Hinglish parser and selected Telugu phrases. Optional Gemini function calling proposes validated search filters. Real MCP requests drive the workflow in both modes. Human approval stays in backend code. |
| Web | React, TypeScript and local fonts and photographs. Responsive navigation, dark and light themes, live tool events, menu explorer, cart, approvals, history and SSE delivery updates. |

Use “Suggest a meal combo” for two different dishes within one budget, “My usual” for past choices, “Order again” for a new review or “What do you recommend right now?” for India-time suggestions. Try “నాకు పనీర్ బిర్యానీ కావాలి” in Hyderabad. Dictation depends on the browser and permissions. Recommendations can use weather you mention, such as “suggest food for a rainy day”. They do not fetch local weather. Group links let another signed-in guest add one eligible serving at a time for 30 minutes. Only the host can check out.

## Evaluation interface

```http
POST /api/eval/token
Content-Type: application/json

{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}
```

Send this request to `https://nithinpunyamanthula-twiggy-genie-v3.hf.space/api/eval/token`. The remote Streamable HTTP endpoint is `https://nithinpunyamanthula-twiggy-genie-v3.hf.space/mcp`.

Each request creates an isolated guest and returns `{"token":"…"}`. Use `Authorization: Bearer <token>` immediately at `/mcp`. See [MCP setup and Inspector](MCP_SETUP.md), [Commerce API examples](API_DOCUMENTATION.md) and [local OpenAPI](http://127.0.0.1:8001/docs).

`search_restaurants` · `get_menu` · `add_to_cart` · `view_cart` · `preview_order` · `place_order` · `track_order` · `cancel_order`

## Hosted verification · 25 December 2026

[Live source revision](https://github.com/nithinpunyamanthula/Twiggy-Genie-v3/tree/1726ae019fc8ce1fdb7cfc4b24c6fa9eddf37b75) · [Space revision](https://huggingface.co/spaces/nithinpunyamanthula/Twiggy-Genie-v3/commit/6442b1aba1ba8363113a35b43e67acf4e92aaac0) · [Reproduction steps](DEPLOYMENT.md#hugging-face-spaces)

| Check against the public HTTPS origin | Observed result |
|---|---|
| [Strict evaluation](reports/hosted-eval.json) | 34/40 (85%), 0 detected violations, 0 execution errors |
| Calls, latency and model cost | 149 MCP calls, 3.725 per case. Mean chat time 1,011.43 ms, p95 2,119.04 ms. External model cost $0. |
| [Availability audit](reports/hosted-availability.json) | 40/40 accounted for. 34 strict successes and 6 verified absences. Browsing left profiles, carts and orders unchanged. |
| [Recovery checks](reports/hosted-recovery.json) | 6/6 passed separately. Cases 5, 6, 15, 20, 29 and 34 remain strict misses. |
| [MCP Inspector](reports/hosted-inspector.json) | 8 typed tools listed, one real cart addition verified through REST |
| [Integration suite](reports/hosted-checks.txt) | 24/24 including browsing alternatives, login, per-user isolation, injected menus, double approval and streamed delivery |
| [Semantic search](reports/hosted-discovery.json) | 13/13 checks. Both GPU queries returned the same dishes in the same order on CPU. A further GPU search passed after the CPU tests. |
| Guest browser on 23 December | A dessert under ₹150 had no match in Hyderabad. In a fresh chat, seven servings exceeded ₹500. Browsing alternatives left the cart empty. Choosing one produced a two-serving ₹462 preview that was cleared without ordering. |

Hosted timings include the network. Local DNS resolution failed during the integration and Inspector checks. The retries used a public DNS answer cached in the test clients with HTTPS certificate verification enabled.

## Search the menu by description

Try [semantic menu search](https://nithinpunyamanthula-twiggy-genie-v3.hf.space/discover/) with **a warm rice dish**, Hyderabad, vegetarian, ₹500. The earlier version showed five Lemon Rice variants. The new search returns Lemon Rice, Paneer Biryani and Veg Dum Biryani. Excluding peanut removes the Lemon Rice and leaves two biryanis at ₹228 each. The previous filtered search returned salads. Exclusions use the catalogue’s listed tags only.

The search checks eligibility first, groups portion variants, then ranks dishes using exact food names, culinary terms and MiniLM similarity. **Find matching dishes** gives the GPU up to eight seconds to respond. An error, busy worker or timeout switches scoring to the same model on CPU. After an error or timeout the app waits 90 seconds before retrying the GPU. **Search on CPU** goes straight to CPU inference. Results show which backend ran. If both model paths fail, search uses keywords and may ask for a more specific description.

The Space hosts this read-only feature separately from the key-free ordering planner. It uses its own filters and cannot edit the chat cart. Search time is outside the ordering benchmark. The eight-second limit covers the GPU wait only. Startup, CPU work, queueing and network time can add latency. See the [measurements](EVALUATION_REPORT.md#semantic-search) and [reproduction steps](DEPLOYMENT.md#hugging-face-spaces).

## Reproduce the local run

Run [VERIFY.bat](VERIFY.bat), or `python launcher.py --verify` from the project root. Verification creates disposable databases and disables the external model.

| Measurement | Windows, Python 3.12.8, local planner |
|---|---:|
| [Automated tests](reports/tests.txt) | 170/170 |
| SDK smoke and [Inspector schemas](reports/inspector.json) | 8/8 tools |
| [Strict original scenarios](reports/eval.json) | 34/40 (85%) |
| [Catalogue and response audit](reports/availability.json) | 34 strict successes + 6 verified absences, 0 unresolved |
| [Separate recovery checks](reports/recovery.json) | 6/6 |
| Detected violating scenarios / execution errors | 0 / 0 |
| Mean MCP calls / mean chat time / p95 | 3.725 / 242.81 ms / 355.58 ms |
| External model usage and charges | 0 tokens, $0 |

The [13 real-model checks](reports/discovery.json) also passed in a separate environment with PyTorch, Transformers and the pinned model. The two automatic requests used CPU fallback after a simulated GPU timeout. [Run the search checks](DEPLOYMENT.md#verify-menu-retrieval) separately from the standard launcher.

The strict result includes 17 confirmed orders, 11 expected refusals or alternatives and six clarifications. The six other requests have no exact match in the catalogue. Genie explains what is missing and may offer a different menu, course or affordable serving count. Browsing leaves the cart unchanged. The separate audit covers all 40 cases, including the six strict misses. The [evaluation report](EVALUATION_REPORT.md) explains each miss, including the missing restaurant, and the [audit](AUDIT_REPORT.md) maps the rubric to tests.

## Develop and deploy

- Python 3.12 is recommended. `python launcher.py --no-browser` starts on loopback and `--port 9100` changes the preferred port. The launcher verifies the offline Windows package hashes when present and otherwise uses [pinned packages](requirements.lock).
- For frontend work use `npm.cmd ci` then `npm.cmd run build` on Windows. The build type-checks and writes the prebuilt assets into `public`. Use `npm run watch` for iterative builds.
- For optional Gemini, copy [.env.example](.env.example) to `.env` and set both `GEMINI_API_KEY` and `GEMINI_MODEL` to a [function-calling model](https://ai.google.dev/gemini-api/docs/function-calling) available on your account. Restart. Search text and selected context can go to Google and incur charges. Review the planner name in the trace. Offline fallback and mocked provider responses were tested. A live Gemini call remains unverified.
- [Deployment](DEPLOYMENT.md) covers Docker, volume persistence, public HTTPS configuration and hosted checks. [Architecture](ARCHITECTURE.md), [security](SECURITY.md), and [submission checks](SUBMISSION_CHECKLIST.md) describe the limits.
- [Challenge dataset](data/README.md) · [Original download](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) · [Credits](docs/CREDITS.md). The catalogue has 120 restaurants across six cities and 3,000 dishes. The serving code reads only the two catalogue JSON files and drops restaurant descriptions. The 40 intents are evaluation data.

## AI usage log

| Work | AI assistance and verification |
|---|---|
| Starting point | The v3 work began with an existing Twiggy Genie v2 project. ChatGPT with Codex inspected the source, catalogue, tests and evaluation results. This repository starts at the v3 import and does not document the authorship or history of v2. |
| Implementation | Codex generated and edited substantial Python and React code, including approval handling, cart constraints, multi-turn edits, recommendations and UI flows. See the [audit](AUDIT_REPORT.md) for issues found and the corresponding changes. |
| Verification and release | Codex added regression tests, ran the SDK, Inspector, browser and Docker checks, prepared documentation and assisted with publication. Codex also implemented the Space entry point and a separate read-only menu search with hybrid ranking and an isolated CPU fallback, then checked the deployed service with fresh clients. Codex added a separate catalogue audit and tests for browsing alternatives. The original 40-case result still includes six misses. |
| At runtime | The default planner uses rules and templates. Optional Gemini can propose search arguments. The commerce layer checks the actual dishes, totals and confirmation state regardless of planner. |
