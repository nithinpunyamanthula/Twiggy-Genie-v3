# Security boundaries

This challenge app simulates purchases. Use synthetic data. The service does not process payments, verify real addresses, certify ingredients or contact restaurants.

## What the backend enforces

| Boundary | Design | Evidence |
|---|---|---|
| Identity | Argon2id passwords. Random, expiring bearer credentials stored as digests. Each protected request resolves the owner. Logout revokes that session. | [HTTP tests](tests/test_http.py) |
| Food eligibility | The profile and cart constraints intersect. Allergen tags are unioned. Diet and city are checked against catalogue rows at edit, preview and placement. | [Policy tests](tests/test_policy.py) |
| Authorization | One current preview per user, digest lookup, expiry, stage, exact snapshot and version. An immediate SQLite write transaction revalidates before saving. The first approval over ₹2,000 rotates the ID and creates no order. | [Concurrency and stale review tests](tests/test_journeys.py) |
| Chat | Dedicated affirmative turn plus matching display handle. A new turn consumes the pending chat decision. The Gemini planner has a single search proposal capability. The agent keeps real IDs and confirmations out of model context and public traces. | [Planner](tests/test_planner.py) and [provider failure cases](tests/test_provider.py) |
| Catalogue | All restaurant descriptions are discarded during serving index construction. React escapes returned text. Production uses only dishes and restaurants. | The HTTP tests exercise all eight injected descriptions. |
| Groups | Random invitation in the URL fragment, digest lookup and 30-minute lifetime. A guest can add a single eligible serving. Host address, approval and history remain private. | Group policy and HTTP tests |
| Transport | SDK host and origin checks, 64 KiB limits, same-origin frontend, CSP and no-store responses. Loopback MCP forwarding uses the socket port and a fixed address. | Origin, payload and SDK tests |

The preview design follows [OWASP transaction authorization guidance](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html). See the [MCP transport rules](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) and [Gemini function calling](https://ai.google.dev/gemini-api/docs/function-calling). These are design references. No independent certification is claimed.

## Limits before public exposure

- A valid direct REST/MCP client can assert a yes. The server cannot prove that an external assistant displayed a preview. A real purchase would need a trusted human authorization surface.
- Only listed tags are checked. Cross-contact, missing tags, unsupported restrictions and natural-language mistakes remain possible. Verify the displayed review. Guest restrictions apply to their additions. Existing host dishes are not checked against each guest.
- Browser session storage is readable by same-origin scripts. Protect the origin, guard against XSS, avoid third-party scripts and use HTTPS. A database backup includes addresses, history and dialogue with active approval material. Protect the volume and restrict backups.
- API limits are in memory. Apply proxy-level request limits on API and MCP, connection limits for streams, trusted proxy settings, log redaction and spending limits for any model provider. Preserve the unauthenticated evaluation-token contract. Use shared limits and transactional storage before adding replicas.
- Keep secrets out of Git, command history, recordings, crash reports and issue trackers. Use host secrets or an ignored local `.env`. Gemini receives the search text and selected prior search hints when enabled. User-supplied text itself may contain private data. Browser dictation may use a remote speech service.
- On exposure revoke the affected session, group invite or provider secret and invalidate affected previews. Share a sanitized reproduction privately with the maintainer.
