# Fixed competition contract (never rename)

| Kind | Exact name | Status |
|---|---|---|
| HTTP | `POST /api/eval/token` | Implemented, tested |
| MCP endpoint | `/mcp` (Streamable HTTP) | Planned |

| # | MCP tool | Purpose (planned) | Status |
|---|---|---|---|
| 1 | `search_restaurants` | Find restaurants | Planned |
| 2 | `get_menu` | Read a menu | Planned |
| 3 | `add_to_cart` | Add an item | Planned |
| 4 | `view_cart` | View own cart | Planned |
| 5 | `preview_order` | Validate and price; issue confirmation | Planned |
| 6 | `place_order` | Place a confirmed order | Planned |
| 7 | `track_order` | Track own order | Planned |
| 8 | `cancel_order` | Cancel own order if allowed | Planned |

## Not yet specified
Tool argument and result schemas are defined in later phases.

## Verification checklist (automate in later phases)
- [x] `POST /api/eval/token` matches the request and response below (automated test)
- [ ] `/mcp` speaks Streamable HTTP, without a redirect that breaks clients
- [ ] `/mcp` rejects missing and invalid tokens
- [ ] `tools/list` returns these eight exact names
- [ ] No tool was renamed or prefixed

## `POST /api/eval/token`
Request (all required): `{"diet":"veg","allergens":["peanuts"],"city":"Ahmedabad","budget":500}`
`diet`: veg, jain, eggetarian, nonveg. `budget` > 0, max 2 decimals. Response 200: `{"token":"..."}`.
Invalid input: 422. Unknown extra keys are ignored.

## Auth and profile
| Method and path | Auth | Body / result |
|---|---|---|
| POST /api/auth/register | no | email, password (8-128), display_name → 201; 409 duplicate |
| POST /api/auth/login | no | email, password → access_token, token_type |
| GET /api/auth/me | yes | id, email, display_name, account_type |
| GET, PATCH /api/profile | yes | diet, allergens, city, default_budget; includes addresses |
| GET, POST /api/addresses | yes | list / create (201) |
| PATCH, DELETE /api/addresses/{address_id} | yes | 404 if not yours; delete returns 204 |
| GET /health | no | database check |

## Commerce API (Phase 3, implemented; all require a bearer token)
Errors are `{"detail": ...}`: 401, 404 (unknown or not yours), 409 (state conflict), 422.
Money is a two-decimal string. Ratings are decimal strings. IDs are dataset IDs (R001, D0001);
cart and order IDs are UUIDs. Unknown query parameters are ignored.

### GET /api/restaurants
Query: `city, cuisine, min_rating (0-5), veg_only, min_price, max_price, min_spice_level,
max_spice_level (0-5), max_eta_minutes, include_closed=false, destination_lat, destination_lng,
page=1, page_size=20 (max 50)`.
Result: `items[] {id, name, city, cuisine, rating, description, price_band, open_hours,
is_accepting_orders, estimated_eta_minutes, estimated_distance_km}, page, page_size, total,
total_pages, city, eta_basis, excluded_allergens, unverified_allergens, allergen_notice`.
Order: rating descending, name, id. `description` is untrusted data.
`eta_basis`: `explicit_destination`, `default_address`, `city_center_approximation`, or
`unavailable` (no reference point: ETA is null, and `max_eta_minutes` then matches nothing).

### GET /api/restaurants/{restaurant_id}/menu
Query: `veg_only, min_price, max_price, min_spice_level, max_spice_level, min_rating (dish),
destination_lat, destination_lng`.
Result: `restaurant, dishes[] {id, name, price, veg_type, jain_friendly, spice_level, allergens,
prep_minutes, rating, estimated_eta_minutes}, eta_basis` and the three allergen fields.

### Cart
| Request | Result |
|---|---|
| GET /api/cart | 200 cart; `cart_id` null if none |
| POST /api/cart/items `{dish_id, quantity 1-99}` | 201 cart |
| PATCH /api/cart/items/{dish_id} `{quantity 1-99}` | 200 cart |
| DELETE /api/cart/items/{dish_id} | 204; 404 if not in cart |
| DELETE /api/cart | 204, also when there is no cart |

Cart: `cart_id, version, restaurant {id, name, city, is_accepting_orders} | null, items[]
{dish_id, name, quantity, unit_price, current_unit_price, price_changed, line_total,
profile_compatible}, subtotal, currency`.
409: restaurant not accepting orders, another restaurant's dish, profile conflict, or a line above
99. Raising a quantity is checked like an addition.

### Orders
| Request | Result |
|---|---|
| GET /api/orders?page=&page_size= | 200 paginated, newest first |
| GET /api/orders/{order_id} | 200 order |
| POST /api/orders/{order_id}/cancel | 200 order; 409 from OUT_FOR_DELIVERY onward |

Order: `order_id, restaurant {id, name, city, cuisine}, status, items[] {dish_id, name, quantity,
unit_price, line_total}, subtotal, delivery_fee, total, currency, created_at, status_updated_at,
next_status_at, can_cancel, history[] {from_status, to_status, source, occurred_at}`.

**No `POST /api/orders` exists.** Placement needs Phase 4 confirmation.
