# Twiggy Genie audit

## Baseline and scope

The supplied Twiggy-Genie-v2.zip (SHA-256 8aca7b4ed05cd05e68c5d2433ea1fdf86db4487ff90302abe7aff1036d322bcb) was extracted into an empty workspace. The original archive remains the rollback source. Reviewed the Python application, React source, launcher, scripts, tests, packaging, configuration and reports before editing source. The baseline on Windows with Python 3.12 passed 26 tests, SDK smoke, 34 of 40 strict scenarios and 6 independent recovery checks. See [Windows baseline](reports/baseline-windows.json). The baseline used 147 tool calls with mean 277.15 ms and p95 440.28 ms. The evaluator checks selected constraints and is not an exhaustive safety proof.

## Gaps identified

| Priority | Finding at intake | Correction and verification target |
|---|---|---|
| High | A bare affirmative could consume the session's first pending approval even when a client had never received that review. A pending turn also survived a browser refresh. | Bind every chat approval to the displayed handle. Test missing, stale and rotated handles. |
| High | A new exclusion on a free-form follow-up could be lost. Direct IDs skipped spice checks. Some ingredient lists and unsupported negations were partially parsed. | Preserve restrictions, recheck direct selections and ask on uncertainty. |
| High | Numeric bounds lost decimals and multiple caps. A constraint-only edit could add a random food. | Keep the tightest limit, handle budget edits separately, test totals and ambiguous requests. |
| High | “Remove one” removed the entire line. “What is the total?” failed to present a review. Invalid explicit order references could fall through to the newest order. | Test complete conversations and reject ambiguous destructive actions. |
| High | SDK functions may accept undeclared fields. The REST menu ignored filters and the GET quantity field incorrectly required an integer object on a string-based query. | Align validation and test real HTTP, MCP input and output. |
| Medium | The Gemini path accepted the first matching call even in a mixed response and local merging could discard tighter model filters. No live provider evidence. | Constrain and validate a single search plan, preserve local boundaries, test outages and invalid outputs. |
| Medium | A mobile breakpoint hid Explore. No theme switch or match explanations. Stale group menus and multiple live SSE streams could affect usability. | Verify desktop and mobile interactions against the live API. |
| Medium | The container lacked an image health check. Compose omitted timing overrides. API request limits trusted a declared length. | Test startup, bounded requests, CI, persistence and same-origin access. |
| Data | Missing inventory and a nonexistent venue prevent six literal outcomes. The earlier dessert proof only counted restaurants by cuisine. | Audit all named dishes, preserve strict misses and publish separate follow-ups. |

## Existing controls worth keeping

The official SDK, in-process catalogue index, Argon2id, digested sessions, serialized SQLite writes, versioned cart validation, full snapshot comparisons, rotated approval IDs, owner predicates and discarded restaurant descriptions are appropriate for a single-instance simulator. SQLite avoids a second database dependency on the target laptop. The existing client uses fixed loopback HTTP. The deployment copies only the two serving JSON files.

## Verification matrix after changes

The [Windows log](reports/tests.txt) records 158 tests passing. Existing test files remain intact. The entries below identify representative independent checks.

| Requirement | Implementation | Evidence |
|---|---|---|
| M1 registration, login, logout and authenticated sessions | `genie/main.py` and `genie/db.py` | `test_auth_session`, `test_new_token_every_call` and browser signup/login/logout |
| M1 address, city, budget, diet, allergens and coordinates | `genie/models.py`, `genie/commerce.py`, `frontend/panels.tsx` | `test_invalid_inputs_fail_closed`, `test_diet_allergy_precedence`, `test_profile_reset_invalidates_preview` and saved profile in Chrome |
| M1 ownership of carts, previews and orders | `genie/db.py` and `genie/commerce.py` | `test_mcp_contract_and_isolation`, `test_guest_cannot_read_or_approve_host_order` |
| M2 restaurants, menus, cuisine, veg, price, rating, spice, tags and travel | `genie/catalogue.py`, `genie/models.py`, REST and MCP handlers | `test_api_and_filters`, `test_read_query_and_menu`, `test_intersection_and_eta`, `test_direct_id_spice`, phrase tests and [catalogue cross-check](reports/catalogue.json) |
| M2 add, set, replace, remove, clear and restrict | `genie/commerce.py` and `genie/agent.py` | `test_full_conversation`, `test_budget_edits`, `test_failed_batch_is_atomic`, group and clear in Chrome |
| M2 preview, placement, delivery states and cancellation | `genie/commerce.py`, `genie/main.py` | `test_sse_lifecycle` observes all five active states and late rejection. `test_mcp_contract_and_isolation` checks terminal cancellation. |
| M3 exact /mcp, Streamable HTTP, bearer and typed eight-tool contract | `genie/protocol.py` and `genie/client.py` | [Inspector](reports/inspector.json), [SDK run](reports/docker.txt), `test_strict_mcp_arguments`, `test_origin_restrictions` |
| M4 natural language, simultaneous constraints, clarification and memory | `genie/language.py`, `genie/phrases.py`, `genie/agent.py` | [60 language cases](tests/test_phrases.py), `test_refine_recommendations`, `test_ambiguous_dishes`, `test_quantity_clarification_then_id` |
| M4 ranking, alternatives, multi-turn edits and model fallback | `genie/recommend.py`, `genie/catalogue.py`, `genie/agent.py` | `test_combo_and_reorder`, `test_alternative_keeps_servings`, `test_explicit_single_serving_wins` and [provider tests](tests/test_provider.py) |
| M4 visible calls, SSE, user approval and live cart | `frontend/api.ts`, `frontend/main.tsx`, `genie/client.py` | [Chrome journeys](reports/browser.txt), `test_chat_context_and_consent`, `test_missing_display_handle` |
| M5 allergens, diets, budgets, closures and injections | `genie/catalogue.py`, `genie/commerce.py` | `test_profile_cannot_be_relaxed`, `test_sticky_caps_and_rollback`, `test_closed_menu`, `test_all_injected_descriptions`, `test_injection_no_checkout` |
| M5 preview ownership, expiry, edits and replay | `genie/commerce.py` and `genie/db.py` | `test_approval_expires`, `test_approval_cannot_survive_edit_or_swap`, `test_price_and_closure_rechecked`, `test_stale_group_update`, SDK replay |
| M5 threshold and duplicate protection | `genie/commerce.py` | `test_approval_threshold_and_rotation` covers exactly ₹2,000 and above, `test_double_approval_stale_handle`, `test_concurrent_real_checkout` and `test_double_submit_is_atomic` |
| M5 prevent model authorization | `genie/language.py`, `genie/agent.py` | `test_privileged_tool_is_not_exposed`, `test_mixed_actions` and `test_validated_intersection` |
| M6 all supplied intents, timings, cost, failures and traces | `scripts/evaluate.py`, `scripts/recovery.py`, `scripts/inventory.py`, `scripts/availability_eval.py` | [34/40 strict](reports/eval.json), [6/6 follow-up](reports/recovery.json), [all-category evidence](reports/inventory.json), [6 verified absences](reports/availability.json) |
| Engineering, distribution and UX | `Dockerfile`, `compose.yaml`, `.github/workflows/verify.yml`, `launcher.py`, `frontend/` | Windows VERIFY.bat, npm build, Chrome checks, healthy Compose, restart and smoke. Remote CI, HTTPS and microphone hardware remain unverified. |

## Remaining risk

The single-process turn lock and rate limits are process-local. A direct bearer client must collect consent itself. Guest links authorize limited contributions. A hosted provider can incur charges. The fallback parser is intentionally bounded and the supplied cases cover only 13 distinct phrasings. See [security](SECURITY.md), [the evaluation](EVALUATION_REPORT.md) and [submission checks](SUBMISSION_CHECKLIST.md).
