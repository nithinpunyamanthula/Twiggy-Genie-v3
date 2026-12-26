# Twiggy Genie architecture

## One application process

FastAPI serves the React bundle, the Commerce API, streamed chat and the official Python MCP SDK’s stateless Streamable HTTP application. An external assistant and Genie both connect to the same authenticated route. Genie uses an SDK client over loopback HTTP. It never uses an arbitrary Host header to decide where to forward credentials.

```mermaid
flowchart TD
    UI["React and TypeScript"] -->|"POST /api/chat"| G["Genie state machine"]
    G -->|"SDK client"| M["Bearer auth and /mcp"]
    EXT["Inspector or external assistant"] --> M
    UI -->|"Menus, account and groups"| R["Commerce REST API"]
    R --> S["Shared commerce rules"]
    M --> S
    S --> D["SQLite transactions"]
    S --> C["Allowlisted catalogue"]
    D --> T["Order clock"]
    T -->|"Authenticated SSE"| UI
```

The serving process reads the two catalogue JSON files. It discards restaurant descriptions when constructing the index. The runtime does not read `intents.json`. Only the audit, test and evaluation tools need the other files. Profiles, sessions, active carts, previews, order snapshots and invitation digests are stored in SQLite. See [the schema](genie/db.py) and [catalogue loader](genie/catalogue.py).

## Data model

The catalogue joins `dishes.restaurant_id` to `restaurants.id`. Each user owns one cart. The mutable tables use SQLite foreign keys from `uid` to `users.id` with cascading deletion.

| Table | Key | What it stores |
|---|---|---|
| `users` | `id` | Optional unique email and password hash, profile, cart, active constraints and cart version. Guests omit credentials. |
| `sessions` | `digest` | Multiple sessions per user, each with its own expiry and dialogue. |
| `previews` | `uid` | At most one current snapshot per user, a unique confirmation digest, approval stage and expiry. |
| `orders` | `id` | One immutable checkout snapshot per order, placement time, simulation interval and cancellation flag. |
| `invites` | `uid` | At most one active group link per host, with its unique digest and expiry. |

## Authentication and ownership

Registration uses Argon2id through argon2-cffi. Login returns an opaque random bearer token that can be revoked by logging out. Sessions last seven days by default. Only a digest of the bearer is used for lookups. The eval endpoint creates a new isolated guest and a new token per request. The token middleware derives ownership on every MCP request, including list and initialize. The API has no request parameter for choosing another account’s owner ID.

The browser stores its bearer in session storage. The API accepts Authorization headers and does not rely on cookies. There is a process-local limiter on API routes. Use HTTPS, a trusted reverse proxy, persistent rate limiting, carefully scoped origins, secret management and a retention policy before real use. The local filesystem and database require protection. The session’s dialogue record contains the active checkout handle for Genie. It is never included in the tool trace or the model context. No production checkout or payments are implemented.

## Constraint handling

1. Intersect the saved profile with additional request restrictions. Dietary categories form nested sets. Jain requires both veg and the Jain flag. Vegetarian allows veg. Eggetarian allows veg or egg. Non-vegetarian permits all three. Allergen exclusions are unioned, including common aliases. The tighter stated spending and ETA limits win.
2. Check each actual dish against one open restaurant, city, tags, price and ETA. Default city coordinates are the arithmetic mean of the city’s restaurant locations. A supplied latitude and longitude override them. A typed address is a label, without geocoding.
3. Distance uses the Haversine formula with radius 6,371 km. Travel minutes are rounded up from distance × 60 / 20. ETA is preparation plus travel. Multiple dishes from the same venue cook in parallel and the slowest sets the estimate. The simulator uses a separate accelerated clock.
4. A cart holds one venue, at most 50 servings per dish and no hidden fees. Compute all totals in integer rupees. “Under ₹300” becomes a ₹299 cap. “Within ₹300” allows ₹300. The effective budget, ETA, diet and exclusions passed on add persist for later edits until the cart is cleared. Spice guides the selection and can be revised by a follow-up. Updating a profile while a cart exists requires explicit clearing.
5. Known constraints that cannot be represented, such as vegan or halal certification, prompt a clarification. This is tag filtering over a synthetic dataset. Missing tags and kitchen cross-contact are not verifiable.

When a search has no eligible result, `genie/agent.py` uses read-only tools to check related dishes and the lowest eligible price. A party that exceeds the budget can see how many servings fit. A missing restaurant may lead to an offer to view a different menu. A missing course requires a choice before switching categories. The response includes `availability` and an optional `browse_action`. The client renders that action as a new chat request. Selection and approval remain separate steps.

## Checkout protocol

```mermaid
flowchart TD
    A["Cart edit"] --> B["Invalidate previous preview"]
    B --> C["Recheck and preview"]
    C --> D{"Explicit approval?"}
    D -->|"No or edit"| E["Stop or revise"]
    D -->|"Yes"| F{"Valid snapshot and owner?"}
    F -->|"No"| E
    F -->|"Yes"| H{"Over ₹2,000 on first approval?"}
    H -->|"Yes"| I["Rotate ID and ask again"]
    I --> D
    H -->|"No"| J["Commit one simulated order"]
```

A preview stores an opaque token digest, owner, canonical snapshot, expiry and stage. Its lifetime defaults to 300 seconds. A subsequent preview replaces the previous one. An edit increments the cart version and invalidates the old token in the same transaction. This includes edits by invited friends. The placement transaction starts with SQLite `BEGIN IMMEDIATE`, re-reads ownership and expiry, reconstructs the cart from the current catalogue and compares the full snapshot. It either rotates the ID for the high-value step, or saves one order, clears the cart and deletes approvals and invitations. Replay, cross-user access, expiry, closure and mutation fail. A changed price or a new exclusion cannot be silently accepted.

Genie binds a separate review handle to its displayed preview. Only a dedicated, allowlisted affirmative turn can enter the placement branch. “Yes, but…” does not count. The web client must send the current review handle on every approval. A missing or stale handle fails closed. A direct MCP client receives the actual confirmation ID and must manage human consent itself. The server can enforce ordering, ownership, expiry, a second token and single use. It cannot prove what a separate assistant showed a person.

## Agent and data boundaries

- [Language parser](genie/language.py) extracts common English, Romanised Hindi and selected Telugu terms, quantities, exclusions and price or time bounds. The optional Gemini planner can only propose a structured `search_restaurants` call. Code validates parameters, keeps locally extracted restrictions and checks the saved profile independently. The app works without a provider. Complex or unusual phrasing can still be misunderstood.
- [Agent](genie/agent.py) keeps pending review, choices, focus and request constraints per session. Browse requests return choices. A sufficiently specific order request can add a dish and preview it. An ambiguous request asks a single question. A stock mismatch leaves the cart untouched. Alternatives require a new choice. “My usual” looks up the last non-cancelled order and rechecks its dishes against the current menu. “Order again” and the history button rebuild the eligible order with its original quantities in one transaction. A swapped or adjusted cart needs a new preview.
- [SDK client](genie/client.py) streams named running and completed events. Trace fields exclude tokens, confirmation IDs, addresses, raw tool inputs and model reasoning. The chat stream emits generated text in chunks and a structured final event. The local planner uses templated responses. The displayed latency includes delivery of the full streamed response.
- [Group links](genie/commerce.py) carry an expiring random capability in the URL fragment. The browser removes it from the address bar after reading it. An authenticated guest can inspect eligible dishes and append one serving at a time. Guest restrictions apply to the guest's additions. The host’s restrictions apply to the full cart. The invite does not reveal the host address or grant checkout. Existing host items are not certified for every participant. The host sees group changes by polling every 2.5 seconds. The backend rejects group batches.
- [Order simulation](genie/commerce.py) derives the visible status from the persisted order time and step size. Each default step lasts 20 seconds. Cancellation is terminal and allowed only before PREPARING. The API rechecks the bearer while streaming changes by SSE. A reconnect computes the current status from disk. The UI opens at most three event streams and polls history as a fallback.

## Tradeoffs and implementation references

The one-process design keeps deployment and local startup simple. SQLite serializes writes. Use a shared transactional database and a shared queue or lease for multiple replicas. API ingress limits, invite abuse protection, email verification, recovery flows and observability need more work for production. No public deployment, real-device microphone test or live model result is implied by the local tests.

- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) and [Streamable HTTP transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) inform the pinned SDK v1 implementation.
- [OWASP transaction authorization](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html), [password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) and [prompt injection prevention](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html) provide design references, without implying certification.
- [Gemini function calling](https://ai.google.dev/gemini-api/docs/function-calling) and [generateContent](https://ai.google.dev/api/generate-content) document the optional provider interface.

## Hosted search

The [Space entry point](hosting/space/app.py) mounts a separate Gradio page at `/discover/`. The [search module](genie/discovery.py) filters the public catalogue by city, opening status, diet, excluded tags and price before embedding. Supported limits in the query may tighten the selected filters. The selected profile and cart from chat stay separate. The search can never approve an order.

Search keeps one offer per base dish. It prefers an explicitly requested size, then the lowest price, highest rating, shortest delivery time and finally the dish ID. A small culinary vocabulary links terms such as “crepe” to dosa and “rice” to biryani. These terms support retrieval only. Ingredient checks always use the structured catalogue. Recognized food terms must all be present in the name, cuisine or related terms. Exact names rank first. The remaining results combine 75% [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) cosine similarity with 25% literal term coverage. Up to five distinct dishes are shown. Broad descriptions are approximate.

Automatic search waits up to eight seconds for a GPU result. Scheduling errors, timeouts or invalid scores trigger CPU inference with the same pinned MiniLM weights, pooling and eligibility checks. The service limits GPU requests to one at a time and pauses new GPU attempts for 90 seconds after a failure. A late allocation skips inference if its deadline has expired. The **Search on CPU** button bypasses scheduling. A dedicated CPU process keeps Transformers device probes out of the parent that starts ZeroGPU workers. It receives only the query and eligible labels over a local pipe. It runs one batch at a time and caches the model, so a cold load can add latency. A clearly labeled keyword search preserves the same filters if model loading or inference fails on both devices. Ordering and MCP are independent of this search.

## Added workflow details

`genie/phrases.py` handles supported Telugu expressions, common misspellings and numeric units. Requests for alternatives and refinements retain relevant limits and serving counts. A user can tighten restrictions on an existing cart with `constrain`. Relaxation requires starting fresh, and the saved profile remains authoritative. Reading an item by ID is separate from adding it.

When a named request is over budget for the requested party size, the agent first checks whether fewer servings of that same food fit. A read-only retry carries the original filters, the offered quantity and the cart version. For missing dishes, the default fallback groups portion variants and ranks eligible alternatives by price. A restaurant hint uses that restaurant’s own matching dishes. The comparison button uses the displayed cards, including their serving count. Ties follow display order. A changed cart invalidates the choices, and selecting a card still goes through the versioned cart edit and separate preview.

For a two-dish suggestion, `genie/recommend.py` examines up to 100 eligible dishes ordered by ascending price, keeps pairs with different base names from one venue within the remaining amount, then ranks by combined dish rating, slowest ETA, total and IDs. The agent saves the offered IDs and version. Choosing both issues one MCP mutation. A stale version, wrong venue, bad quantity, excluded ingredient or excessive total rolls back the complete batch. The same primitive supports whole-order review. A group invite cannot use batch mode.

The optional model receives the current search text and, when relevant, prior query, cuisine, count and sorting hints. One allowlisted search function call is validated. Model additions trigger a choice before cart mutation. Local hard limits survive merging, and availability and totals are checked again in commerce. Service errors, malformed calls and timeouts use the local plan. No model prompt contains a stored approval token, profile address or restaurant description.

`genie/main.py` bounds streamed API request bodies and uses authenticated SSE responses. `genie/protocol.py` closes the generated input schemas to extra fields and validates them before SDK dispatch. `scripts/inspector_check.py` creates an isolated guest, runs the Inspector CLI using a disposable config and revokes the session afterward. The HTTP integration suite uses real temporary Uvicorn instances.
