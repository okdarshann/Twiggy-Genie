# Twiggy Genie

## Project overview
AI-powered food ordering platform: Twiggy Commerce API, Twiggy MCP Server and Genie chat app.

## Features and feature status
| Feature | Status |
|---|---|
| Repository foundation and dataset inspector | Phase 1 |
| Database schema and migrations | Phase 2, tested |
| Registration, login, profile, addresses, eval token | Phase 2, tested; account UI available |
| Dataset import | Verified: 120 restaurants, 3,000 dishes |
| Restaurant search, menus, delivery ETA | Phase 3, tested |
| Carts, order tracking, cancellation, status simulator | Phase 3, tested |
| Order preview, confirmation, placement, safety engine, budgets | Phase 4, PostgreSQL-tested |
| MCP server (8 tools) | Phase 5, PostgreSQL-tested |
| Genie agent, chat page and account-gated web access | Phase 6, PostgreSQL-tested with a scripted model |

## Technology stack
Python 3.12, uv, FastAPI, PostgreSQL, SQLAlchemy 2.x, Alembic, Pydantic v2, pydantic-settings,
official MCP Python SDK, React 18 and Vite. The web client is in `apps/web`; a Next.js frontend is
not built.

## System architecture
See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Prerequisites
Python 3.12, [uv](https://docs.astral.sh/uv/), Git and Node.js. PostgreSQL 16 (or Docker).

## Installation and local setup
```bash
uv sync
cp .env.example .env   # then edit it
docker compose up -d db
docker compose exec db createdb -U twiggy twiggy_test   # match POSTGRES_USER
```

## .env.example configuration
`DATABASE_URL` and `JWT_SECRET` (32+ characters) are required. The password in both database URLs
must match `POSTGRES_PASSWORD`. Run all commands from the repository root.

## Database setup
```bash
uv run alembic upgrade head
uv run alembic downgrade -1                        # drops the schema and its data
uv run alembic revision --autogenerate -m "description"   # review before applying
```

## Dataset import instructions
Put the files from the official ZIP directly in `data/source/` (ignored by Git), then:
```bash
uv run alembic upgrade head
uv run python -m app.cli.import_dataset            # dry run
uv run python -m app.cli.import_dataset --apply
```
Expected: 120 restaurants, 3,000 dishes, no errors or warnings; a second apply reports all unchanged.
Mapping: `config/import_mapping.json`. Any invalid record blocks the whole import.
Field details and data cautions: [docs/DATABASE.md](docs/DATABASE.md).

## Frontend and backend execution commands
Start PostgreSQL and apply migrations first, then run the API and web client in separate terminals:

```bash
# Terminal 1, from the repository root
uv run uvicorn app.main:app --app-dir backend --reload

# Terminal 2
cd apps/web
npm install
npm run dev
```

Open `http://localhost:5173` for the React storefront; its Vite dev server proxies `/api` to the
API at `http://localhost:8000`. The homepage is the Twiggy landing page and Genie chat is at
`/genie`. Genie requires an account; unauthenticated visitors are redirected to `/login`, where
they can log in or register. The landing header shows Sign in or Sign out based on the saved token.
Registration sets the declared diet, allergens, city, budget and a default home address. The account
page lets users update diet, allergy and budget settings and manage saved delivery addresses; name and
email are view-only, and the mobile number is taken from the default address. The Genie page shows
the basket as a bill on the right on wider screens and as a toggleable panel on narrow screens. The
bearer token is stored in `localStorage`; token expiry is controlled by `ACCESS_TOKEN_EXPIRE_MINUTES`
(60 minutes by default). The public
`POST /api/eval/token` endpoint remains unchanged, but the storefront no longer creates guest tokens
automatically. Allergen data is user-declared; verify ingredients with restaurants. Configure
`LLM_API_KEY` and `AGENT_MODEL` in `.env` to enable live Genie responses. `MCP_SERVER_URL` must point
to this server's `/mcp` endpoint.

The responsive landing page uses a centered orange hero with a city-aware search form and floating
city menu, three service cards, and burger/pizza cut-outs on larger screens. Its floating Genie orb
shows overall page scroll progress. The animated orb uses the SVG artwork in
`apps/web/src/genie-orb.svg`. Search submissions continue into the Genie chat.

## Tests
```bash
uv run pytest
```
Phase 4 was verified on PostgreSQL 16: all 191 tests passed, including migrations, trigger and
concurrent-placement tests. The real dataset imported without errors; preview and placement also
passed for the six restaurants with injection-like descriptions, without creating saved addresses
or high-value approvals.
Phase 5 was verified on PostgreSQL 16: all 214 tests passed, the real dataset imported with 120
restaurants and 3,000 dishes, and an official MCP SDK client completed search, menu, cart, preview,
placement, tracking and cancellation through `/mcp`.
Phase 6 was verified on PostgreSQL 16: all 236 tests passed, including migration `0005` and agent
API/MCP confirmation flows using a scripted model. `GET /genie` returned 200 with its Content
Security Policy. A live LLM provider has not been tested.
Dataset tests run when the official files are in `data/source/`, otherwise they are skipped.
Database tests need `TEST_DATABASE_URL` naming a `*_test` database, which they wipe.
The dataset migration and importer were locally verified on PostgreSQL 16: 120 restaurants and
3,000 dishes imported with no warnings, and a repeat import reported all records unchanged.

## API endpoint documentation
See [docs/API_CONTRACT.md](docs/API_CONTRACT.md). Register with `POST /api/auth/register`, then
`POST /api/auth/login`, and send `Authorization: Bearer <token>`.

## Commerce API (Phases 3 and 4)
All endpoints below need `Authorization: Bearer <token>`.

| Method and path | Purpose |
|---|---|
| GET /api/restaurants | Search; city defaults to your profile city |
| GET /api/restaurants/{R001}/menu | Menu filtered by your profile |
| GET /api/cart, DELETE /api/cart | View or clear your cart |
| POST /api/cart/items | `{"dish_id":"D0001","quantity":1}` |
| PATCH, DELETE /api/cart/items/{D0001} | Change quantity or remove |
| GET /api/orders, GET /api/orders/{id} | Track your orders |
| POST /api/orders/{id}/cancel | Cancel before dispatch |

| PUT /api/cart/budget | Set a budget you explicitly stated |
| POST /api/orders/preview | Validate, price and issue a confirmation ID |
| POST /api/orders/approve | Record high-value approval (trusted app only) |
| POST /api/orders/place | Place the previewed order |

```bash
curl -X POST http://localhost:8000/api/orders/preview -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{}'
curl -X POST http://localhost:8000/api/orders/place -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"confirmation_id":"<from preview>"}'
```
Payable total = dish prices + `DELIVERY_FEE_INR` (a placeholder flat fee you should confirm).
Request and response details: [docs/API_CONTRACT.md](docs/API_CONTRACT.md).

```bash
curl "http://localhost:8000/api/restaurants?city=Pune&cuisine=Chinese&max_eta_minutes=40" \
  -H "Authorization: Bearer $TOKEN"
curl "http://localhost:8000/api/restaurants/R001/menu?veg_only=true&max_price=250" \
  -H "Authorization: Bearer $TOKEN"
curl -X POST http://localhost:8000/api/cart/items -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" -d '{"dish_id":"D0001","quantity":1}'
```

Search filters: `city`, `cuisine`, `min_rating` (restaurant), `veg_only`, `min_price`, `max_price`
(dish price), `min_spice_level`, `max_spice_level`, `max_eta_minutes`, `include_closed`,
`destination_lat` with `destination_lng`, `page`, `page_size` (max 50). Profile diet and allergen
rules always apply.

### Delivery estimate and its limits
`ETA = dish prep minutes + ceil(haversine km x 1.25 / 25 km/h x 60)`. Both numbers are
configurable. The destination is, in order: your coordinates, your default address in that city, or
an approximate city centre (`eta_basis` says which). It is not routing, live traffic or, for the
city-centre case, door-to-door. City-centre references: (c) OpenStreetMap contributors (ODbL), as
supplied in the project brief and not independently verified.

The dataset covers Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune. A profile city outside
these (such as Ahmedabad) gets no restaurants.

### Order simulator
Run it beside the API:
```bash
uv run python -m app.cli.run_order_simulator          # keeps running; Ctrl+C to stop
uv run python -m app.cli.run_order_simulator --once   # one tick
```
Each tick moves a due order one step. Delays are set by the `ORDER_*` variables. Tracking a due
order also advances it one step, so it can be tried without the worker.

## Evaluation test-token generation
```bash
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Ahmedabad","budget":500}'
# {"token":"..."}
```

## Test login accounts
Pending. Will be created by a documented demo seeding script.

## MCP server connection instructions
`POST /mcp`, Streamable HTTP, bearer token. See [docs/MCP.md](docs/MCP.md).

## Evaluation results
None yet.

## Deployment URLs
Not deployed.

## AI usage log
| AI tool/model | Phase | Tasks | Components | Human review |
|---|---|---|---|---|
| Claude (Claude Sonnet 5.5, web app) | 1 | Scaffolding, inspector, tests, docs | All Phase 1 files | Pending |
| Claude (Claude Sonnet 5.5, web app) | 2 | Schema, migration, importer, auth, tests, docs | `backend/`, `tests/integration/` | Pending |
| Claude (Claude Sonnet 5.5, web app) | 2 correction | Dataset audit, migration 0002, importer, tests | `backend/`, `config/`, docs | Pending |
| Claude (Claude Sonnet 5.6, web app) | 3 | Commerce API, migration 0003, simulator, tests, docs | `backend/`, `tests/`, docs | Pending |
| Claude (Claude Sonnet 5.6, web app) | 4 | Safety, budget, confirmation, migration 0004, tests, docs | `backend/`, `tests/`, docs | Pending |
| Claude (Claude Sonnet 5.6, web app) | 5 | MCP server, tests, docs | `backend/`, `tests/`, docs | Pending |
| Copilot SDK (VS Code) | 6 | Integrated Genie agent, chat UI, migration 0005, tests, dependency declarations, docs | `backend/app/agent/`, `backend/app/api/agent.py`, `apps/web/`, `backend/migrations/`, docs/tests | Pending |

## Known limitations
- Allergen data is as declared; no cross-contamination information.
- Diet and allergen filtering is basic. Unrecognised allergens (e.g. sesame) are reported as
  `unverified_allergens` in search and menus, and block adding to cart, preview and placement.
- The delivery fee is a configured flat placeholder. There is no per-dish stock data.
- The backend cannot prove a human said yes. Orders up to the threshold rely on the client asking;
  above it, only a holder of `TRUSTED_APPROVAL_KEY` can record approval.
- An "explicit" budget is whatever the authenticated client sends; a model could raise it.
- ETA is an estimate without routing or traffic.
- No rate limiting: the public eval endpoint creates a user per call, and login is unthrottled.
- No token revocation (deactivating a user does block their tokens).
- Injection detection in the audit is heuristic and mainly English.
- Collection roles and relationships in the audit are guesses to be verified.

- MCP has no tool to remove cart items; see [docs/MCP.md](docs/MCP.md).

## Secret scanning
```bash
uvx pre-commit install --hook-type pre-commit
uvx pre-commit run --all-files
gitleaks git .   # full history; needs the gitleaks binary, run before pushing
```

## Genie web agent
Chat UI at `/genie`. Setup and limits: [docs/AGENT.md](docs/AGENT.md).
