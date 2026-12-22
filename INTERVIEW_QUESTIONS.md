# Questions from judges

### 1. Why does the confirmation ID live in backend code?

A model can misinterpret a reply. The server gives the owner a short-lived token bound to a specific snapshot, version and approval stage. Genie exposes a separate display handle to chat. Changes invalidate the preview. Above ₹2,000 the first call only rotates the token. A direct external client must still obtain human consent.

### 2. How does Genie decide whether to ask or act?

A request to browse produces options. A specific eligible order can populate the cart and produce a preview. “Make it two” with an empty cart asks for the dish and remembers the count. Alternatives require a fresh choice. Only an allowlisted affirmative with the matching displayed review can trigger placement in chat.

### 3. Explain an evaluation failure and its resolution.

Delhi has no chicken biryani. The agent searches again for related chicken dishes while respecting the budget and leaves the cart empty. In a regression the selection defaulted to one serving. We made the offered count take precedence over a missing clarification count and tested both three servings and an explicit reduction to one. Recovery passes. The original order stays a strict miss.

### 4. How do you prevent prompt injection?

The loader projects restaurant fields and discards all descriptions. We test the eight injected records with a real MCP client. The model sees only a search function, request text and restricted prior search hints. Unrecognized fields or mixed calls fall back to local parsing. Catalogued names are data. Only application code chooses the privileged branch.

### 5. How do you enforce dietary restrictions?

Jain requires both vegetarian and Jain-friendly. Vegetarian excludes egg and meat. Eggetarian allows vegetarian and egg dishes. A nonveg profile permits all categories. We intersect stricter requests and union exclusions, checking the whole cart at mutation, preview and placement. Listed tags cannot establish kitchen safety.

### 6. How do you maintain context?

SQLite stores focus, ranked choices, pending constraints and the review state by session. The current cart and orders are scoped to the account. An optimistic version check rejects stale edits, including concurrent contributions. A new chat clears dialogue and keeps the cart.

### 7. Why MCP?

The official SDK exposes a typed, discoverable contract shared by the web agent, Inspector and other assistants. The loopback HTTP hop adds overhead, but it lets the demo exercise the same authentication, schemas and errors as an external client.

### 8. How is user isolation enforced?

Authentication derives the user from an unexpired opaque bearer. All cart, preview and order queries use that identity. A group capability permits a limited menu and one addition per call. Guests cannot place the host’s order or retrieve their address.

### 9. How do you prevent duplicates?

SQLite serializes the write with BEGIN IMMEDIATE. The winner checks expiry, stage, ownership, current availability and the canonical snapshot, saves one order and consumes the preview. Other submissions find no usable token. A five-way HTTP race and a six-way database race test this.

### 10. How would you scale it?

Move cart, order and preview state into PostgreSQL. Use row locks or conditional writes and a unique consumption record in one transaction. Replace the in-process turn lock and rate limits with shared equivalents. Publish committed order changes through an outbox to SSE workers. Keep the current SQLite deployment single-instance until load measurements justify that cost.
