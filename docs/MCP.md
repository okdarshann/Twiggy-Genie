# Twiggy Genie MCP server

Lets MCP-compatible AI assistants search, fill a cart and order on behalf of one authenticated user.

| | |
|---|---|
| Endpoint | `POST /mcp` (local `http://localhost:8000/mcp`; HTTPS in production) |
| Transport | Streamable HTTP, stateless, JSON responses. `GET`/`DELETE` return 405 |
| SDK | official `mcp` 2.3.x (protocol `2026-07-28` and the older `initialize` handshake) |
| Auth | `Authorization: Bearer <token>` on every request (eval or login token) |

```mermaid
flowchart TD
  A[MCP-compatible assistant] -->|Bearer token| G["/mcp: Host, Origin, token checks"]
  G --> S[SDK Streamable HTTP and tool router]
  S --> C[catalog service]
  S --> K[cart service]
  S --> O[order_confirmation and orders services]
  K --> SF[safety and budget]
  O --> SF
  C --> DB[(PostgreSQL)]
  K --> DB
  O --> DB
```

## Tools
| Tool | Parameters (`?` = optional) | Returns |
|---|---|---|
| `search_restaurants` | `city?`, `cuisine?`, `min_rating?`, `max_eta_minutes?`, `include_closed?`, `veg_only?`, `min_price?`, `max_price?`, `max_spice_level?`, `page?`, `page_size?` (default 10) | `items[]`, `total`, `city`, `eta_basis`, allergen notice |
| `get_menu` | `restaurant_id` | `restaurant`, `dishes[]` compatible with the profile |
| `add_to_cart` | `dish_id`, `quantity?` (-99 to 99, default 1; positive adds, negative removes, zero rejected) | cart |
| `view_cart` | none | cart: lines, fee, `payable_total`, budget |
| `preview_order` | `address_id?` | `confirmation_id`, `expires_at`, `preview`, `summary`, `high_value_approval_required` |
| `place_order` | `confirmation_id` | order |
| `track_order` | `order_id` | order with status history |
| `cancel_order` | `order_id` | cancelled order |

Restaurant search has no free-text query because the backend has none.

Success results carry `structuredContent`, plus text with a one-line summary and the same JSON:
```json
{"cart_id": "…", "items": [{"dish_id": "D0001", "quantity": 2, "line_total": "199.00"}],
 "delivery_fee": "40.00", "payable_total": "239.00", "currency": "INR"}
```

## Errors
- HTTP: `401` (`UNAUTHORIZED` no token, `INVALID_TOKEN` bad/expired/inactive), `403` bad Origin,
  `421` bad Host, `400` bad content type or JSON, `413` body over 64 KB.
- Tool errors: `isError: true` with
  `{"error": {"code": "BUDGET_EXCEEDED", "message": "…", "context": {…}}}`.
  Service codes are kept (for example `CART_EMPTY`, `ORDER_PREVIEW_STALE`,
  `HIGH_VALUE_APPROVAL_REQUIRED`). Where a service has none, the MCP layer adds
  `RESTAURANT_NOT_FOUND`, `DISH_NOT_FOUND`, `ORDER_NOT_FOUND`, `ORDER_NOT_CANCELLABLE`,
  `CART_CONFLICT` or `VALIDATION_ERROR`. `UNSUPPORTED_CITY` is an error here (REST returns 200).
- Arguments that do not match the input schema are rejected by the SDK with a text error, no code.

## Security model
- The user comes only from the verified token. Unknown arguments such as `user_id` are ignored.
- Stateless: there is no MCP session for another user to reuse.
- No budget argument: a model cannot raise the user's budget through MCP. A budget explicitly set
  earlier through REST still applies, as in Phase 4.
- The approval key is removed from the settings given to tools. Orders above ₹2,000 need
  `POST /api/orders/approve` from the trusted app with the same `confirmation_id`.
  No MCP tool or argument can provide approval, so external MCP clients cannot complete orders
  above ₹2,000.
- Host and Origin are checked. Localhost is allowed only when `APP_ENV` is not `production`.
  Set `MCP_PUBLIC_URL` (https in production); add others with `MCP_ALLOWED_HOSTS` and
  `MCP_ALLOWED_ORIGINS`. Behind a proxy, the `Host` header must match one of these.
- Dataset text is untrusted data.

## Run and test
From the repository root:
```bash
uv sync
uv run alembic upgrade head
uv run python -m app.cli.import_dataset --apply
uv run uvicorn app.main:app --reload
```
In another terminal:
```bash
B=http://127.0.0.1:8000
TOKEN=$(curl -s -X POST "$B/api/eval/token" -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Pune","budget":500}' \
  | python3 -c 'import sys,json; print(json.load(sys.stdin)["token"])')

curl -i "$B/mcp" -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"1"}}}'
# 200. Without the Authorization header, or with "Bearer bad": 401.
```
MCP Inspector (needs Node.js), command line:
```bash
npx -y @modelcontextprotocol/inspector@2.18.0 --cli "$B/mcp" --transport http \
  --header "Authorization: Bearer $TOKEN" --method tools/list
npx -y @modelcontextprotocol/inspector@2.18.0 --cli "$B/mcp" --transport http \
  --header "Authorization: Bearer $TOKEN" --method tools/call --tool-name view_cart
```
In the Inspector web UI (not tested here), choose Streamable HTTP, enter the URL and add an
`Authorization` header with value `Bearer <token>`.

Other clients: configure a Streamable HTTP server with the URL and that header. Clients that only
support OAuth sign-in cannot connect.

Restaurants open by Indian time. Outside opening hours search is empty unless `include_closed`
is true, and ordering is refused.

## Known limitations
- `add_to_cart` reduces or removes a line with a negative quantity. A cart holds one restaurant, so
  switching restaurants still needs `DELETE /api/cart` (REST).
- The backend cannot prove the user said yes before `place_order`; orders up to ₹2,000 rely on the
  client asking. A third-party assistant cannot complete high-value orders above ₹2,000.
- `preview_order` returns the user's own delivery address and phone number to the assistant.
- No rate limiting. No OAuth discovery. Delivery fee (₹40) is an unconfirmed placeholder.
- Not tested: HTTPS deployment, a reverse proxy, Claude Desktop or other third-party assistants.
