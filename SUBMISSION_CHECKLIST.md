# Submission checklist

## Completed locally

- [x] Preserve original archive and official records. Keep the strict evaluator and original tests.
- [x] Run Windows verification, SDK smoke, MCP Inspector discovery and a real tool call.
- [x] Check unavailable requests against the full catalogue and verify that browsing alternatives leaves carts, profiles and orders unchanged.
- [x] Record strict successes, misses, timings, tool traces and separate recovery outcomes.
- [x] Rebuild React with TypeScript checks and run Chrome flows at desktop and mobile sizes.
- [x] Build the Linux image with Compose, test health, verify the non-root runtime, inspect serving data and confirm persistence through a restart.
- [x] Include deployment configuration, CI workflow, security boundaries, a demo and judge answers.

## Review against the Round 2 brief

| Requirement | Where to verify |
|---|---|
| M1 · Authentication and isolated profiles | [Test logins](README.md#setup-and-test-logins) and [HTTP tests](tests/test_http.py) |
| M2 · Search, cart, lifecycle and cancellation | [API](API_DOCUMENTATION.md) and [commerce implementation](genie/commerce.py) |
| M3 · Authenticated Streamable HTTP and eight tools | [Token contract](README.md#evaluation-interface), [Inspector](MCP_SETUP.md) and [schemas](genie/protocol.py) |
| M4 · Multi-turn edits, clarification and review | [Demo](DEMO_SCRIPT.md) and [journeys](tests/test_journeys.py) |
| M5 · Diet, allergen, budget, confirmation and injection checks | [Security boundaries](SECURITY.md) and [policy tests](tests/test_policy.py) |
| M6 · At least 25 end-to-end cases and metrics | [All 40 results](EVALUATION_REPORT.md) and [runner](scripts/evaluate.py) |
| G1–G3 · Trace, order memory and SSE | [Architecture](ARCHITECTURE.md) and [browser checks](reports/browser.txt) |
| Bonus | Hinglish, time-based suggestions, shared carts and browser-dependent speech input and output. Weather context comes from the user. Microphone hardware remains unverified. |

[Setup and AI usage](README.md) · [Configuration](.env.example) · [Data model and trade-offs](ARCHITECTURE.md) · [CI](https://github.com/nithinpunyamanthula/Twiggy-Genie-v3/actions)

The recorded checks use public examples and synthetic orders. The organizer runs the hidden evaluation independently.

## Public verification on 22–26 December 2026

- The repository opened in Chrome Incognito on 22 December. A fresh guest could use the [public solution](https://nithinpunyamanthula-twiggy-genie-v3.hf.space/) and reach simulated delivery.
- The [hosted suite](reports/hosted-checks.txt) passed all 36 checks, including [shortlist comparisons and alternative orders](reports/ordering-comparison.json), owner isolation and high-value approval. [Inspector](reports/hosted-inspector.json) and the Python SDK connected over HTTPS.
- [Strict results](reports/hosted-eval.json) and [separate follow-ups](reports/hosted-recovery.json) record the same six original misses as the local run. The [availability audit](reports/hosted-availability.json) confirmed each missing target and verified read-only behavior.
- The [public semantic search](https://nithinpunyamanthula-twiggy-genie-v3.hf.space/discover/) passed [13 route checks](reports/hosted-discovery.json). The Hyderabad vegetarian rice search with peanut excluded returned two distinct biryanis on both GPU and CPU. A GPU recheck succeeded after CPU inference. A [separate local run](reports/discovery.json) forced GPU unavailability and verified real CPU fallback. See [search timings and limits](EVALUATION_REPORT.md#semantic-search).
- The [public history](https://github.com/nithinpunyamanthula/Twiggy-Genie-v3/commits/main/) now includes commits on each day from 22 through 26 December. [Deployment notes](DEPLOYMENT.md#hugging-face-spaces) cover startup, temporary data and how to repeat the checks. Future uptime and the personal walkthrough remain outside these checks.
