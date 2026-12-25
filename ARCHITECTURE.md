# Architecture

Twiggy Genie is a Python modular monolith with a React/Vite browser client and one PostgreSQL
database. HTTP and MCP are adapters around the same services. Genie uses the MCP client protocol
for commerce operations; it does not call order services directly.

## System diagram

```mermaid
flowchart LR
  B[Browser: React + Vite] -->|JSON and NDJSON, bearer auth| API[FastAPI routes]
  API -->|chat orchestration| Agent[Genie agent]
  Agent -->|Streamable HTTP, forwarded user token| MCP[MCP endpoint: /mcp]
  Ext[External MCP client] -->|Streamable HTTP, bearer auth| MCP
  API --> Services[Shared business services]
  MCP --> Services
  Agent -->|LLM provider, tool calls| Model[Configured OpenAI compatible model]
  Services --> Models[SQLAlchemy models and sessions]
  Models --> DB[(PostgreSQL)]
  Import[Dataset import CLI] --> Services
  Sim[Order lifecycle simulator] --> Services
```

`POST /api/agent/chat` and `/confirm` retain JSON responses. The additive `/chat/stream` and
`/confirm/stream` endpoints send newline-delimited JSON events for assistant text, tool name/status,
and completion metadata. Tool arguments and results are not part of the trace. The stream does not
contain bearer credentials, approval keys, or backend order confirmation IDs. The browser renders
the trace and existing dish, preview, and order cards from the safe completion data.

## Backend boundaries

```mermaid
flowchart TB
  subgraph Inputs
    HTTP[FastAPI API]
    MCP[MCP tools]
    AGENT[Agent orchestration]
    CLI[Import CLI and simulator]
  end
  HTTP --> SVC[app/services]
  MCP --> SVC
  AGENT -->|MCP protocol| MCP
  CLI --> SVC
  SVC --> DB[(PostgreSQL)]
  HTTP --> AUTH[Verified bearer identity]
  MCP --> AUTH
```

- `backend/app/api/` validates HTTP requests and serializes responses.
- `backend/app/mcp_server/` validates MCP transport/auth and adapts the eight fixed tools.
- `backend/app/agent/` manages conversations, model calls, and trusted web confirmation steps.
- `backend/app/services/` owns catalog, safety, budget, cart, delivery, and order rules.
- `backend/app/models/` maps PostgreSQL tables; Alembic migrations define schema changes.
- `backend/app/simulator/` advances order lifecycle through the order service.

The user identity comes from a verified bearer token. User owned reads and writes are scoped to that
user. MCP tool arguments cannot provide identity, alter a user's budget, or record high-value
approval. Restaurant and dish text are data only; safety rules use structured dietary and allergen
columns.

## Data model

```mermaid
erDiagram
  users ||--o| user_profiles : has
  users ||--o{ user_addresses : owns
  users ||--o{ carts : owns
  users ||--o{ orders : places
  users ||--o{ conversations : owns
  restaurants ||--o{ dishes : offers
  restaurants |o--o{ carts : scopes
  carts ||--o{ cart_items : contains
  dishes ||--o{ cart_items : references
  carts ||--o| orders : becomes
  orders ||--|{ order_items : snapshots
  orders ||--o{ order_status_events : records
  users ||--o{ order_confirmations : previews
  carts ||--o{ order_confirmations : binds
  order_confirmations ||--o| high_value_approvals : may_have
  conversations ||--o{ conversation_messages : contains
```

Core tables:

| Table | Purpose |
|---|---|
| `users`, `user_profiles`, `user_addresses` | Authentication, declared diet/allergens/city/budget, saved delivery destinations |
| `restaurants`, `dishes` | Imported catalogue, source IDs, structured safety fields and raw source JSON |
| `carts`, `cart_items` | One active cart per user, one restaurant per cart, price snapshots and version |
| `order_confirmations`, `high_value_approvals` | Expiring, single-use immutable preview and trusted second approval |
| `orders`, `order_items`, `order_status_events` | Placed order snapshots and lifecycle history |
| `conversations`, `conversation_messages` | Per-user Genie history, tool results and pending server-side preview state |

PostgreSQL constraints enforce unique email/source IDs, one active cart, one default address,
positive quantities, nonnegative totals, and ownership bindings. Commerce writes run in
transactions. Order line names and prices are snapshots so later catalogue changes do not rewrite
past orders. See [docs/DATABASE.md](docs/DATABASE.md) and the Alembic migrations for exact columns.

## Order and confirmation flow

```mermaid
sequenceDiagram
  participant U as User
  participant W as Web and agent
  participant M as MCP endpoint
  participant S as Shared services
  participant D as PostgreSQL
  U->>W: Request food or checkout
  W->>M: Search, menu, cart, preview tools
  M->>S: Verified user and validated arguments
  S->>D: Scoped transactional checks and preview snapshot
  D-->>W: Preview and opaque server-side confirmation state
  W-->>U: Show the preview and ask for confirmation
  U->>W: Confirm
  opt Total exceeds ₹2,000
    W->>W: Ask for a second explicit confirmation
    W->>S: Trusted server records approval using server-only key
  end
  W->>M: place_order with stored confirmation ID
  M->>S: Recheck ownership, expiry, fingerprint, safety and approval
  S->>D: Consume preview and create order atomically
```

The web flow asks twice above ₹2,000 and requires `TRUSTED_APPROVAL_KEY` on the trusted server.
External MCP clients cannot complete orders above ₹2,000: MCP has no approval tool or argument,
and the key is never passed to the model or MCP tool settings. If trusted approval is not
configured, web high-value placement fails closed too. A preview ID shown to the browser is an
application handle; the underlying confirmation ID remains server-side.

## Safety and budget decisions

`services/safety.py` checks normalized structured diet and allergen values. Unknown profile
allergens and missing or unknown dish classifications fail closed. Empty dataset allergen metadata
means no allergen was declared, not a guarantee about cross-contamination. Restaurant or dish names
and descriptions never change these decisions.

`services/budget.py` uses current dish prices and configured delivery fee. An explicitly set cart
budget takes precedence over a profile default. Reducing an over-budget cart is allowed; adding
items that exceed the limit is rejected. Money uses `Decimal`/PostgreSQL `NUMERIC`.

## Trade-offs

| Choice | Reason | Cost |
|---|---|---|
| Modular monolith | API, MCP, and web agent can share one service layer and database transaction model | Components scale and deploy together |
| PostgreSQL with SQLAlchemy | Strong constraints, row locks, and transactional order placement | Local setup needs PostgreSQL; SQLite is not a production substitute for concurrency checks |
| MCP as the agent commerce boundary | Genie exercises the same public tools external clients use | More protocol work than direct service calls |
| NDJSON over HTTP for chat streaming | Simple one-way tool/status/reply stream while preserving existing JSON endpoints | Client must parse a line stream; tool-call results still wait for each provider round trip |
| Browser speech synthesis for spoken replies | Uses the browser's built-in voice engine without sending speech to a service | Voice choice and quality depend on the browser and operating system |
| Dataset snapshots and structured safety fields | Keeps safety decisions independent from untrusted descriptions and preserves placed orders | Catalogue metadata may be incomplete and must be described honestly |
| Heuristic eval checks | Repeatable local checks against the supplied 40 intent cases | They do not replace human review of model replies |

## Related documentation

- [API contract](docs/API_CONTRACT.md)
- [MCP usage and security](docs/MCP.md)
- [Database schema and import mapping](docs/DATABASE.md)
- [Agent behavior and constraints](docs/AGENT.md)
