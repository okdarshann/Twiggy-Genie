# Project state

## Objective
Twiggy Genie: Commerce API, remote MCP server (8 tools) and the Genie chat app, with per-user
ordering, dietary/allergen/budget/ETA constraints, explicit confirmation and injection protection.

## Stack
Python 3.12, FastAPI, PostgreSQL, SQLAlchemy 2.x, Alembic, Pydantic v2, pydantic-settings, uv,
Next.js (App Router), TypeScript, Tailwind CSS, official MCP Python SDK (Streamable HTTP).

## Current phase
Phase 5 (MCP server, 8 tools at `/mcp`, mcp 2.3.x) implemented and verified locally on PostgreSQL
16: `uv run pytest -q` (214 passed), real dataset import (120 restaurants, 3,000 dishes), and an
official MCP SDK flow through search, menu, cart, preview, place, track and cancel. Human review
pending. Details and limits: `docs/MCP.md`. Next: Phase 6 (agent).

## Previous phase
Phase 4 (safety, budget, confirmation, placement; migration 0004) implemented and verified
locally on PostgreSQL 16. Human review and delivery-fee confirmation remain pending.

Earlier: Phase 2 with dataset corrections. Migration, import and tests verified locally against the
uploaded dataset on PostgreSQL 16.

## Completed deliverables
- Phase 1: foundation and dataset inspector
- Phase 2: schema, auth, profile, addresses, eval token, importer
- Correction: migration 0002, real field mapping, source ID lookup
- Dataset audit: 5 files parsed; 120 restaurants, 3,000 dishes and 40 intents; 12 heuristic
  injection findings. Extracted dataset files match the uploaded archive byte-for-byte.
- Verified locally: `uv run alembic upgrade head`, importer dry-run, first apply (120 restaurants,
  3,000 dishes, zero errors/warnings), second apply (all unchanged), and `uv run pytest -q`
  (45 passed) on Python 3.12.3 / PostgreSQL 16
- Not executed: Docker Compose, Gitleaks. Not verified by a human: everything

- Phase 3: search, menus, ETA, opening hours, profile filtering, allergen aliases, carts, internal
  order creation, tracking, cancellation, simulator, migration 0003
- Phase 3 verified locally on Python 3.12.3 / PostgreSQL 16: `uv run pytest -q` (116 passed),
  migration upgrade and real dataset import succeeded, and API/cart/order tracking/cancellation
  passed against the real catalogue using a disposable database
- Phase 4: fail-closed dietary/allergen checks, cart budgets, saved or clearly labelled simulated
  destinations, immutable order previews, one-time confirmation placement, trusted high-value
  approval, migration 0004
- Phase 4 verified locally on Python 3.12.3 / PostgreSQL 16: `uv run pytest -q` (191 passed);
  migrations and real dataset import passed. Preview/place succeeded for all six injected-text
  restaurants; the run created no saved addresses or high-value approvals.

## Phase 3 files
New: `backend/app/api/{restaurants,cart,orders}.py`, `schemas/{catalog,cart,orders}.py`,
`services/{availability,delivery,cart,orders,errors}.py`, `core/city_centers.py`,
`simulator/{__init__,order_simulator}.py`, `cli/run_order_simulator.py`,
`backend/migrations/versions/0003_order_lifecycle.py`, `tests/test_delivery.py`,
`tests/integration/{commerce_helpers,test_catalog_api,test_cart,test_orders}.py`.
Changed: `main.py`, `api/dependencies.py`, `core/config.py`, `database/session.py`,
`models/{__init__,commerce}.py`, `services/catalog.py`, `tests/integration/{conftest,test_database}.py`,
`.env.example`, README, PROJECT_STATE and four files in `docs/`.

## Outstanding issues
- Confirm the placeholder delivery fee (INR 40).
- Ahmedabad is unsupported (no restaurants in the dataset).
- City-centre coordinates come from the brief and are not verified against OSM.
- No per-dish availability data. No rate limiting.
- Human review of Phases 2–5; Docker Compose and Gitleaks have not been run.

## Confirmed architecture decisions
- Cart additions and order creation reject dishes that conflict with the profile
- One simulator step per order per tick, including after downtime
- Shared service layer for API and MCP
- Genie is an MCP client of the same tools
- Identity from bearer token; safety rules and confirmation enforced in the backend

## Unresolved questions
- Required tool arguments and outputs, if the brief specifies them
- May the dataset be published? (kept out of Git)
- LLM provider and agent framework (Phase 6)
- Human review of the Phase 2 dataset changes and audit findings
- Human review of the Phase 3 API and migration changes

## Pending work
Agent, web UI, deployment, evaluation with the 40 intents.

## Submission readiness
See `docs/SUBMISSION_CHECKLIST.md`. Nothing is verified yet.

## Exact next phase
Phase 6: Genie agent as an MCP client. MCP must not receive `TRUSTED_APPROVAL_KEY`.
