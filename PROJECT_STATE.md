# Project state

## Objective
Twiggy Genie: Commerce API, remote MCP server (8 tools) and the Genie chat app, with per-user
ordering, dietary/allergen/budget/ETA constraints, explicit confirmation and injection protection.

## Stack
Python 3.12, FastAPI, PostgreSQL, SQLAlchemy 2.x, Alembic, Pydantic v2, pydantic-settings, uv,
official MCP Python SDK (Streamable HTTP), React 18 and Vite. The web client is in `apps/web`; a
Next.js frontend is not built.

## Current phase
Phase 6 (Genie agent, chat API and web client) implemented and verified on PostgreSQL 16:
`uv run pytest -q` (236 passed), including migration `0005` and agent/MCP confirmation tests using a
scripted model. `GET /genie` returned 200 with a Content Security Policy. The real dataset is
available and the Phase 5 MCP flow was previously verified against it. The React/Vite client now
contains a public Twiggy landing page, account registration/login, and protected Genie chat at
`/genie`. The landing header exposes sign-in or sign-out based on the saved token. Registration
sets the user's declared diet, allergens, city, budget, and default home address. Bearer tokens are
stored in `localStorage`; the storefront no longer creates guest
evaluation tokens, though the public evaluation endpoint remains unchanged. The account page supports
diet, allergy and budget settings plus saved-address management; name and email are view-only, and
phone is shown from the default address. Genie now displays the basket as a bill on wider screens and
a toggleable panel below 1100px. Allergen data is user-declared and users should verify ingredients
with restaurants. The new account and basket UI still needs browser validation.
The frontend production build passed; browser smoke checks confirmed the landing-to-chat query
handoff, wildcard redirect, unauthenticated Genie redirect, and the three-step signup UI, including
per-step validation and Back navigation preserving entered values. Registration and login against
the API remain unverified. The landing
page now has a responsive orange hero with a city-aware search form and floating city menu, three
service cards, and burger/pizza cut-outs on larger screens; the lower sections and floating orb
with page scroll progress remain. Build, desktop/mobile browser checks, image loading, and the
search-to-Genie handoff passed. The orb SVG artwork was updated and rendered in both landing-page
orb instances; the web build passed. A live LLM provider remains untested. Human review pending.
Details and limits: `docs/AGENT.md`.

## Previous phase
Phase 5 (authenticated Streamable HTTP MCP server with eight tools) implemented and verified
locally on PostgreSQL 16. Details: `docs/MCP.md`.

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
- Phase 5: Streamable HTTP MCP server with eight authenticated tools.
  Verified with 214 passing tests and a real-data MCP client flow.
- Phase 6: OpenAI-compatible tool-calling agent, per-user conversations, server-enforced preview
  confirmation, migration 0005, and a standalone `/genie` chat page. Verified with 236 passing
  tests on PostgreSQL 16 (scripted model), migration tests, and a `/genie` HTTP smoke test.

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
- Human review of Phases 2–6; Docker Compose and Gitleaks have not been run.

## Confirmed architecture decisions
- Cart additions and order creation reject dishes that conflict with the profile
- One simulator step per order per tick, including after downtime
- Shared service layer for API and MCP
- Genie is an MCP client of the same tools
- Identity from bearer token; safety rules and confirmation enforced in the backend

## Unresolved questions
- Required tool arguments and outputs, if the brief specifies them
- May the dataset be published? (kept out of Git)
- Live LLM provider/model configuration and testing
- Human review of the Phase 2 dataset changes and audit findings
- Human review of the Phase 3 API and migration changes

## Pending work
Live LLM/browser validation, high-value approval in the web app, deployment, evaluation with the
40 intents, and a production frontend.

## Submission readiness
See `docs/SUBMISSION_CHECKLIST.md`. Phase 6 tests and the `/genie` HTTP response are verified;
live-model, browser, deployment, secret-scan and human-review checks remain.

## Next step
Human-review the Phase 6 confirmation and prompt-injection safeguards, configure a live LLM, and
continue only with the next scope defined by the official brief.

## Phase 6 limitations
No high-value approval flow in the web UI. No live LLM provider or browser-based interaction has
been verified. See `docs/AGENT.md`.
