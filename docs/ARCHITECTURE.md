# Architecture

> Status: database, auth, profile, eval token, catalogue, carts, order tracking and the simulator
> are **implemented**; confirmation, safety engine, MCP, agent and web are **planned**. Schema detail: [DATABASE.md](DATABASE.md).

## Implemented in Phase 2
Catalogue columns are loaded by the import CLI from the official JSON. Public IDs resolve through
`services/catalog.py`. Restaurant descriptions are stored as untrusted text and never interpreted.

```mermaid
flowchart LR
  C[Client] --> R[api routes] --> S[services] --> O[ORM models] --> D[(PostgreSQL)]
  R --> Dep[get_current_user] --> S
  CLI[import CLI] --> S
```
```mermaid
sequenceDiagram
  participant E as Evaluator
  participant A as API
  participant D as DB
  E->>A: POST /api/eval/token (profile)
  A->>D: New user + profile
  A-->>E: {"token"}
  E->>A: Bearer token
  A->>A: Verify signature, expiry, issuer, audience
  A->>D: Load active user by subject
```
`services.auth.authenticate_token` is the single verification path; MCP will reuse it.
ORM models only describe data and integrity; business rules live in services so that REST, MCP
and CLI entry points share them.

## 1. System overview
```mermaid
flowchart LR
  U[User] --> W[Genie web, Next.js]
  W --> G[Genie agent]
  G -->|MCP client| M[MCP server /mcp]
  X[External MCP clients] --> M
  W -->|HTTPS| A[Commerce API]
  M --> S[Business services]
  A --> S
  S --> D[(PostgreSQL)]
```

## 2. Components and responsibilities
```mermaid
flowchart TB
  subgraph Backend
    API[api] --> SVC[services]
    MCP[mcp_server] --> SVC
    AG[agent] -->|MCP protocol| MCP
    SIM[simulator: order lifecycle] --> SVC
    SVC --> M[models / database]
    CORE[core: config, auth] -.-> API & MCP
  end
```
- **Commerce API:** restaurants, menus, carts, orders, lifecycle.
- **MCP server:** authenticated remote adapter exposing eight tools.
- **Genie:** conversation and orchestration; holds no ordering logic.

## 3. Communication flows
- **Frontend to backend:** JSON over HTTPS with a bearer token; CORS limited to configured origins.
- **Backend to database:** SQLAlchemy 2.x sessions, one transaction per commerce operation; schema via Alembic.

```mermaid
sequenceDiagram
  participant W as Web
  participant A as API
  participant S as Service
  participant D as DB
  W->>A: Request + bearer token
  A->>S: Validated input + authenticated user
  S->>D: Scoped transaction
  D-->>W: Result (via service and API)
```

## 4. Data model (conceptual; attributes follow the dataset audit)
```mermaid
erDiagram
  USER ||--o| CART : owns
  USER ||--o{ ORDER : places
  RESTAURANT ||--o{ DISH : offers
  CART ||--o{ CART_ITEM : contains
  DISH ||--o{ CART_ITEM : referenced_by
  ORDER ||--|{ ORDER_ITEM : contains
  USER ||--o{ CONFIRMATION : approves
  CONFIRMATION ||--o| ORDER : authorizes
```

## 5. MCP client-server flow
Genie connects to the same `/mcp` endpoint as external clients, forwarding the user's credential.
```mermaid
sequenceDiagram
  participant C as MCP client
  participant M as /mcp
  participant S as Services
  C->>M: initialize (bearer token)
  C->>M: tools/list
  C->>M: tools/call
  M->>S: Authenticated user + arguments
  S-->>C: Structured result (via MCP)
```

## 6. Authentication, authorization and isolation
```mermaid
flowchart LR
  R[Request] --> V{Token valid?}
  V -- no --> E[401]
  V -- yes --> I[User from verified claims] --> Q[User-scoped service query]
```
- No tool or route accepts a user ID as proof of identity.
- The mounted `/mcp` app needs its own ASGI-level or SDK-provided authorization. FastAPI route
  dependencies do **not** protect mounted apps. Verify the SDK's current auth support in Phase 5.
- Validate token expiry, issuer and audience; validate `Origin` on MCP requests.

## 7. Order confirmation and placement
```mermaid
sequenceDiagram
  participant U as User
  participant G as Client
  participant S as Backend
  G->>S: preview_order
  S-->>G: items, total, ETA, warnings, confirmation_id
  G->>U: Show preview
  U->>G: Explicit approval
  G->>S: place_order(confirmation_id)
  S->>S: Check owner, expiry, unused, cart unchanged, safety rules
  S-->>G: order
```
A confirmation ID proves a preview happened, **not** that a human approved: a model could call both
tools. Planned: Genie records approval from a UI action that the model cannot trigger, and the
backend checks it. External clients depend on their own tool-approval UI; document this limit.

## 8. Safety enforcement
```mermaid
flowchart LR
  C[add / preview / place] --> P[Policy service] --> R{Diet, allergen, budget, availability}
  R -- fail or unknown --> B[Block or require clarification]
  R -- pass --> OK[Continue]
```
Checks repeat at placement, since carts, prices and preferences can change.

## 9. Agent orchestration (Phase 6)
```mermaid
flowchart LR
  Msg[User message] --> L[LLM] --> T{Tool needed?}
  T -- yes --> MC[MCP client] --> L
  T -- no --> Reply[Reply]
```
Tool-call limits per turn; restaurant and menu text passed as data, never as system instructions.

## 10. Streaming (proposed)
```mermaid
flowchart LR
  G[Agent] -->|Server-sent events: text, tool status, approval request| W[Web]
```

## 11. Data flow
Dataset → audit → import (later) → PostgreSQL → services → API/MCP → web, Genie, external clients.

## 12. Security boundaries
Untrusted: browser input, MCP client arguments, LLM output, restaurant and dish descriptions,
dataset files. Trusted: backend services after validation. Secrets stay server-side.

## 13. Technology choices and trade-offs
| Choice | Reason | Alternative and trade-off |
|---|---|---|
| Modular monolith | One deployment, shared services | Separate services: independent scaling, more operations work |
| PostgreSQL | Transactions and constraints for orders | SQLite: simpler, weaker concurrent writes |
| Genie over MCP | Proves the public contract | Direct calls: faster, but two behaviours to test |
| SSE | Simple one-way streaming | WebSockets: two-way, more connection handling |
| Stdlib inspector | No setup | pandas: richer analysis, extra dependency |

## 14. Commerce API (Phase 3)
Routes (`api/restaurants, cart, orders`) validate and serialise only. Rules live in
`services/catalog, availability, delivery, cart, orders`; MCP tools must call these.
Services raise `services/errors.py` exceptions, which `main.py` maps to status codes. The clock is
injected (`get_now`), so tests are deterministic.

### Search and ETA
```mermaid
flowchart LR
  Q[Request] --> P[Profile diet and allergen conditions] --> G[SQL: min prep per restaurant]
  G --> J[Join restaurants: city, cuisine, rating] --> H[Open hours, Asia/Kolkata]
  H --> E[ETA = prep + travel] --> F[ETA filter] --> Pg[Paginate]
```
```mermaid
flowchart LR
  A{Coordinates given?} -- yes --> X[explicit_destination]
  A -- no --> B{Default address in city?} -- yes --> D[default_address]
  B -- no --> C{Known city?} -- yes --> Y[city_center_approximation]
  C -- no --> U[unavailable]
```
Hours and ETA are evaluated in Python on one aggregated row per restaurant (20 per city today).
Move them into SQL if a city grows to thousands of restaurants.

### Cart transaction
```mermaid
sequenceDiagram
  participant S as Cart service
  participant D as PostgreSQL
  S->>D: lock user row (FOR UPDATE)
  S->>D: load dish; check hours and profile
  S->>D: lock or create active cart
  S->>D: change line, version + 1
  S->>D: commit (rollback on any error)
```
The authentication query has already autobegun the transaction, so services commit or roll back
(`database.session.transaction`) instead of calling `begin()`.

### Order creation and lifecycle
`create_order_from_approved_cart` accepts only a server-built `VerifiedOrderApproval` and rechecks
owner, version, fingerprint, expiry, restaurant, profile and duplicates. The type documents the
boundary; it cannot prove that a person approved. That is Phase 4's job.
```mermaid
stateDiagram-v2
  PLACED --> ACCEPTED
  ACCEPTED --> PREPARING
  PREPARING --> OUT_FOR_DELIVERY
  OUT_FOR_DELIVERY --> DELIVERED
  PLACED --> CANCELLED
  ACCEPTED --> CANCELLED
  PREPARING --> CANCELLED
```
### Simulator
`simulator/order_simulator.py` calls `services.orders.advance_due_orders`, which locks due rows
with `FOR UPDATE SKIP LOCKED` and advances each one step. A unique `(order_id, to_status)` also
prevents duplicate transitions. Tracking calls the same function for the caller's own orders.

### Isolation
Cart and order queries filter on the authenticated user ID. Foreign orders return 404. Composite
foreign keys stop an order using another user's cart. The simulator is the one system-wide actor.
