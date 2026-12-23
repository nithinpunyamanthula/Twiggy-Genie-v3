# Connect a real MCP client

1. Launch Twiggy Genie. Obtain a fresh token with [the profile request](API_DOCUMENTATION.md). Use an isolated guest for demonstrations.
2. Use Streamable HTTP at exactly `http://127.0.0.1:8001/mcp`. Send `Authorization: Bearer <token>` on every request, including initialize and tool discovery. For the live demo use `https://nithinpunyamanthula-twiggy-genie-v3.hf.space/mcp` and get the token from `POST https://nithinpunyamanthula-twiggy-genie-v3.hf.space/api/eval/token` on that same host.
3. Initialize the connection with an MCP SDK and list tools. Read `structuredContent.ok` and `code` as well as `isError`. Unknown argument names and schema errors fail before execution.

For clients that accept JSON server definitions, adapt this template to their secret store. Client support for arbitrary bearer headers varies. The app implements bearer authentication, with no OAuth discovery or registration service.

```json
{"mcpServers":{"twiggy":{"type":"http","url":"http://127.0.0.1:8001/mcp","headers":{"Authorization":"Bearer <disposable-token>"}}}}
```

| Tool | Inputs and semantics |
|---|---|
| search_restaurants | Optional query, cuisine, city, restaurant_name, restaurant_id, dish_id, diet, veg_only, nonveg_only, allergens, min_price, max_price, min_rating (venue), min_spice, max_spice, max_eta or max_eta_minutes, budget, quantity, sort_by and limit. Returns matching venues and dishes. The optional `minimum_unit_price` shows the lowest price after eligibility filters and before the quantity × price budget check. An unaffordable candidate never appears in the returned dish list. |
| get_menu | Required restaurant_id. Supports query, dietary and allergen filters, price, venue rating, spice, max_eta, quantity, budget and sort_by. |
| add_to_cart | See [edits](API_DOCUMENTATION.md). Include request constraints on mutation and send expected_version when possible. Additional items are atomic. |
| view_cart | No arguments. Read actual totals, limits and version. |
| preview_order | No arguments. Show exact items, address, total and ETA. Keep the returned ID confidential. |
| place_order | Send only confirmation_id after explicit user approval. On CONFIRM_AGAIN show the preview again and wait for another yes before using the rotated ID. |
| track_order | Send order_id from a successful placement. |
| cancel_order | Send order_id before PREPARING. |

The [Inspector capture](reports/inspector.json) includes the full schemas. A call to search or get_menu has no cart side effects. Pass restrictions on each addition. The saved profile and existing cart restrictions are always rechecked.

## Reproduce on Windows

With the app running, open a second terminal in the project folder. The pinned Inspector CLI is run using an isolated Node 24 binary under ignored runtime files. Node 22.14 worked for the frontend build. Inspector 2.20.0 requires a newer runtime.

```powershell
.\.venv\Scripts\python.exe scripts/smoke.py --base http://127.0.0.1:8001
npm.cmd install --prefix runtime/checks --no-audit --no-fund @modelcontextprotocol/inspector@2.20.0 node@24.24.0 playwright@1.66.1
.\.venv\Scripts\python.exe scripts/inspector_check.py --base http://127.0.0.1:8001
```

The SDK smoke test calls all eight tools and checks replay and cancellation. The Inspector script uses a temporary client config, lists tools, adds D0001, checks REST and logs out. Its output is `runtime/inspector.json`. Run `node scripts/browser_check.mjs http://127.0.0.1:8001` on a disposable local database with Chrome installed to run the additional browser scenarios. The script creates a synthetic registered account.

An invalid origin should return 403. A rejected host typically means the deployed Host header and configured origin differ. Keep the SDK checks enabled. The [transport specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) describes origin validation. The [Inspector project](https://github.com/modelcontextprotocol/inspector) documents its clients.
