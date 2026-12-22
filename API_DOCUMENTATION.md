# Twiggy Commerce API

Start the launcher and open [OpenAPI](http://127.0.0.1:8001/docs). Replace the port if the console selected another one. Use UTF-8 JSON. Protected calls require `Authorization: Bearer <token>`. All money is integer INR.

## Try a complete review in PowerShell

```powershell
$base = 'http://127.0.0.1:8001'
$p = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$session = Invoke-RestMethod "$base/api/eval/token" -Method Post -ContentType application/json -Body $p
$auth = @{ Authorization = "Bearer $($session.token)" }
Invoke-RestMethod "$base/api/restaurants?min_spice=4&max_eta=30&max_price=299" -Headers $auth
Invoke-RestMethod "$base/api/cart" -Method Post -Headers $auth -ContentType application/json -Body '{"dish_id":"D2114","budget":299,"max_eta":30}'
$review = Invoke-RestMethod "$base/api/orders/preview" -Method Post -Headers $auth
$review.cart | ConvertTo-Json -Depth 6
```

Stop at this point for human review. Only after a separate yes, run the following.

```powershell
$body = @{confirmation_id=$review.confirmation_id} | ConvertTo-Json
$result = Invoke-RestMethod "$base/api/orders" -Headers $auth -Method Post -ContentType application/json -Body $body
$result.code
if ($result.ok) {
  Invoke-RestMethod "$base/api/orders/$($result.order.order_id)" -Headers $auth
}
```

Above ₹2,000, `CONFIRM_AGAIN` is a successful HTTP response with `ok=false` and a new confirmation ID. Show that preview and wait for another separate yes. Set `$review = $result` and repeat the placement block only after that approval. A consumed, changed or expired ID fails.

## Routes

All paths in this table start with `/api`. `GET /health` is public and returns `{"ok":true}` after application startup.

| Method and route | Access and contract |
|---|---|
| GET /config | Public. Lists cities, cuisines, supported tags and configured model name. |
| POST /eval/token | Public. Accepts a profile object, including `{}`. Returns exactly `{"token":"…"}` for a new isolated guest each time. |
| POST /auth/signup | Public. JSON fields `email`, `password` (10–150 characters) and optional nested `profile`. Returns a bearer. |
| POST /auth/login | Public. Same credentials. Returns a fresh bearer for the existing user. |
| POST /auth/logout | Revokes the current session. |
| GET /profile | Email and saved profile. Guest email is null. |
| PUT /profile | Replaces the profile. With an existing cart, explicitly allow clearing via `?clear_cart=true`. Revokes invites, approvals and pending dialogue. |
| GET /restaurants, POST /search | Same filter fields as [MCP search](MCP_SETUP.md). Use query parameters on GET or JSON on POST. Repeat the allergens parameter for several tags. Use `max_eta` in REST. |
| GET /restaurants/{rid}/menu | Filter one venue. Defaults to all 25 menu positions before eligibility checks. |
| GET /cart | Items, per-line amounts, effective restrictions, version, address, estimate and group status inside `cart`. |
| POST /cart | See edits below. Returns the new cart, or an error with the original version unchanged. |
| POST /orders/preview | Empty body. Returns validated cart, expiring confirmation ID and threshold flag. |
| POST /orders | JSON field `confirmation_id`. See the approval flow above. |
| GET /orders | Most recent 50 orders for this user. |
| GET /orders/{oid} | Current order, snapshot, cancellation eligibility and simulated deadlines. |
| POST /orders/{oid}/cancel | Valid in PLACED and ACCEPTED. Terminal cancellation prevents subsequent transitions. |
| GET /orders/{oid}/events | Authenticated SSE. Emits `order` events, ending on delivery or cancellation. |
| POST /groups, DELETE /groups | Create or rotate a 30-minute invite on a nonempty cart, or revoke access. |
| POST /groups/join | JSON field `invite` retrieves a restricted menu. Include `change` with one `dish_id` and `expected_version` to contribute. No host address or checkout capability. |
| POST /chat | `{"text":"show a dosa"}`, up to 800 characters. Read SSE `tool`, `delta` and `done` events. On `error` check cart and history before retrying. |

An affirmative chat turn needs `{"text":"yes","review_id":"<displayed review_id>"}`. The review handle differs from the REST/MCP confirmation ID. A second approval needs the new handle. Read streaming responses with an authenticated fetch reader. The browser app contains a working [example](frontend/api.ts).

## Profiles and edits

- `city` supports Bengaluru, Chennai, Delhi, Hyderabad, Mumbai and Pune. Defaults are Hyderabad, vegetarian, ₹500 and no excluded tags.
- `diet` is veg, jain, eggetarian or nonveg. `allergens` uses egg, dairy, peanut, tree_nut, soy, gluten or shellfish. `budget` ranges from 1 to 100000 and optional `max_eta` from 1 to 1440. For precise estimates include both `lat` and `lng`. The address string is a label.
- `{"action":"set","dish_id":"D0079","quantity":2,"expected_version":1}` sets an absolute quantity. `add` increments. `remove` deletes the line. `clear` empties everything. `replace` accepts a new `dish_id`, old `replace_dish_id` and quantity.
- For a Hyderabad vegetarian with ₹900, `{"dish_id":"D0079","additional_items":[{"dish_id":"D0084","quantity":1}]}` adds two lines together. Each dish is limited to 50 servings. All lines must share one open restaurant. Only `add` allows additional items.
- `{"action":"constrain","budget":400}` tightens the whole cart. A looser request cannot relax the current cap. A replacement profile with explicit cart clearance starts fresh.
- Invalid inputs usually return 422. Missing authentication returns 401. Unknown orders return 404. A domain conflict such as BUDGET, ALLERGEN, DIET, CLOSED, STALE or INVALID_CONFIRMATION returns 409. Oversized API bodies return 413 and rate limits return 429. Inspect `code` and `message` when present.
