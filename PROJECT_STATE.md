# Project state

## Objective
Twiggy Genie: Commerce API, remote MCP server (8 tools) and the Genie chat app, with per-user
ordering, dietary/allergen/budget/ETA constraints, explicit confirmation and injection protection.

## Stack
Python 3.12, FastAPI, PostgreSQL, SQLAlchemy 2.x, Alembic, Pydantic v2, pydantic-settings, uv,
official MCP Python SDK (Streamable HTTP), React 18 and Vite. The web client is in `apps/web`.

## Current phase
Phase 7 (streaming chat, demo accounts, docs, evals, and spoken replies) is implemented. Genie now
supports hands-free browser voice turns where speech recognition is available: it shows interim
transcripts, submits each pause through the existing streamed chat, reads replies and order previews
aloud, then listens again. It announces the extra confirmation required for high-value orders and
shows Listening, Thinking, and Speaking states. English, Hindi, and Hinglish are supported with a
persisted language switch, and close dish-name transcription errors are corrected against names
already shown in chat. Speech prefers a lower-pitched matching system voice when available. The
microphone is hidden where recognition is absent. The additive
NDJSON chat and confirm endpoints stream provider text deltas plus safe tool name/status events; the
existing JSON endpoints remain available. The web trace hides tool arguments and confirmation IDs.
Demo accounts seed idempotently from three password environment variables. The architecture guide
is now at the repository root, and the README documents setup, demo logins, MCP, safety, eval results,
and AI usage. Latest frontend verification: `cd apps/web && npm run build` passed, including the
TypeScript check and Vite production build. A local browser preview confirmed the microphone's
rainbow ring and the landing CTA's animated SVG arrow. Browser-mocked checks confirmed chikki/
chicken correction, bilingual summaries, and switching to Hindi while listening. Real microphone
and iPhone Safari behavior need manual validation. The requested
current `uv run pytest` attempt could not connect to `localhost:5432/twiggy_test` (92 passed, 164
setup errors and 1 failure); the previously recorded 257-test PostgreSQL 16 run predates this change.
Static asset serving is constrained to
the built web root; Genie cannot loosen saved diet/allergen restrictions through profile tools, and
completed tool calls are visible in chat. The agent now has bounded transient
provider retries, backoff, fallback, and streaming retry protection after visible output. The spaced
25-intent rerun scored 13/25 (52%) raw and 18/25 (72%) after five explicitly marked scoring
reclassifications; no reply surfaced a model-unavailable error. Full replies and prior results are in
`docs/EVALS.md` and `docs/EVALS_PREVIOUS.md`. Gitleaks scanned 10 Git commits with no history findings;
the working tree had four generic API-key findings in `.env` and `backend/.env`. Neither file was
edited. Cost was not calculated because token prices were not supplied. Human review remains pending.
Vercel Hobby/Neon preparation now proposes two Services: `app` (FastAPI) and `web` (Vite), with
public rewrites for API/MCP and the web catch-all. There are no service bindings because the browser
uses the public same-origin rewrite and backend agent calls are self-calls. JSON validation and the
Vite build passed. Vercel CLI is not installed, so no Vercel runtime build or deployment smoke test
was run. `/mcp` remains stateless and uses the same deployed host; streaming remains bounded by the
300-second Hobby Function duration.
The always-running order simulator cannot progress automatically on Hobby: its second-scale loop
needs an external worker or a different scheduling design. Details: `docs/VERCEL.md`.
The previous Phase 6 (Genie agent,
chat API and web client) was implemented and verified on PostgreSQL 16:
`uv run pytest -q` (238 passed), including migration `0005` and agent/MCP confirmation tests using a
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
orb instances; the web build passed. A live provider was evaluated in Phase 7; see `docs/EVALS.md`.
Human review pending.
The Genie web flow now asks for a second confirmation above the ₹2,000 threshold and needs the
server-only `TRUSTED_APPROVAL_KEY`; MCP tools still cannot approve high-value orders. MCP cart
lines can be reduced or removed with negative quantities. A live-intent evaluation script is
available, but its results have not been run or reviewed.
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
- Not verified by a human: everything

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
  confirmation, migration 0005, and a standalone `/genie` chat page. Verified with 238 passing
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
- Human review of Phases 2–7. Gitleaks ran against the working tree and 10 Git commits; four
  generic-key findings remain in the unedited local `.env` files. Docker Compose started local
  PostgreSQL for the latest tests and evaluation.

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
Review the remaining eval failures, perform a live browser check of streamed replies, tool trace and
spoken replies, complete human review, and decide whether to deploy. No deployment was performed.

## Submission readiness
See `docs/SUBMISSION_CHECKLIST.md`. The current test suite, production build, 25-intent live eval and
Gitleaks scans were run. Browser voice behavior, deployment and human review remain outstanding.

## Next step
Review the seven remaining failed eval cases in `docs/EVALS.md`; keep the explicit profile budget
and high-value confirmation checks fail-closed.

## Phase 6 limitations
The backend cannot prove that the user was asked a second time; only the trusted web orchestration
layer can record high-value approval, and MCP tools remain unable to do so. Browser validation of the
new streaming and spoken replies is still pending. See `docs/AGENT.md`.
