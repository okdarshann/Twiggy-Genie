# Twiggy Genie

Twiggy Genie is a food ordering demo with a FastAPI commerce API, an authenticated Streamable HTTP
MCP server, an AI chat agent, and a React/Vite web app. Backend safety, allergen, diet, budget,
order preview, and confirmation rules are enforced in services.

**Live demo:** [https://twiggy-genie-tan-sigma.vercel.app/](https://twiggy-genie-tan-sigma.vercel.app/)

## Feature status

| Feature | Status |
|---|---|
| Registration, login, profile, addresses | Implemented |
| Dataset import, restaurant/menu search, ETA | Implemented; local dataset files are required |
| Cart, budget, order preview, confirmation and lifecycle | Implemented; PostgreSQL required |
| Safety checks for declared diet and allergens | Implemented; data is not a cross-contamination guarantee |
| `/mcp` and eight fixed tools | Implemented; authenticated Streamable HTTP |
| Genie web chat | Implemented; configure a model provider key and model |
| Chat reply streaming and visible tool trace | Implemented with NDJSON endpoints; live provider verification pending |
| Demo login seed | Implemented; passwords come from environment variables |
| Spoken replies | Browser speech synthesis with an on/off toggle |
| Live intent evaluation | 25 intents rerun; 18 passed (72%) after five marked scoring reclassifications; see [Evaluation](#evaluation) |
| Deployment | Deployed on Vercel ([twiggy-genie-tan-sigma.vercel.app](https://twiggy-genie-tan-sigma.vercel.app/)) |

See [ARCHITECTURE.md](ARCHITECTURE.md) for diagrams, data model, security boundaries, and trade-offs.

## Requirements

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Node.js and npm
- PostgreSQL 16 (or Docker with permission to use its daemon)
- Official dataset files in `data/source/` for catalogue-backed functionality
- An OpenAI-compatible model API key and model name for live Genie replies

## Local setup

From the repository root:

```bash
uv sync
cp .env.example .env
# Edit .env: database credentials, JWT_SECRET, model settings and demo passwords.
docker compose up -d db
uv run alembic upgrade head
docker compose exec db createdb -U twiggy twiggy_test  # create once; match POSTGRES_USER
```

`DATABASE_URL` and `JWT_SECRET` are required. Use a 32+ character random JWT secret. Set
`TEST_DATABASE_URL` to a separate database whose name ends in `_test`; `uv run pytest` drops and
recreates that test database schema. Do not point it at your application database.

If you have the official dataset archive, put its JSON/CSV files under `data/source/` and run:

```bash
uv run python -m app.cli.import_dataset       # validate without writing
uv run python -m app.cli.import_dataset --apply
```

The import mapping is [config/import_mapping.json](config/import_mapping.json). Schema notes and
data caveats are in [docs/DATABASE.md](docs/DATABASE.md).

## Demo logins

Set three distinct passwords (8–128 characters) in `.env` and seed the database:

```dotenv
DEMO_VEG_PASSWORD=
DEMO_JAIN_PASSWORD=
DEMO_NONVEG_PASSWORD=
```

```bash
uv run python scripts/seed_demo_accounts.py
```

The seed is idempotent: it creates missing fixed accounts and does not overwrite existing ones.
The seed creates a saved home address and a profile with the following declared values:

| Login email | Diet | Declared allergen | City | Budget |
|---|---|---|---|---:|
| `demo.veg@example.test` | veg | peanuts | Pune | ₹500 |
| `demo.jain@example.test` | jain | dairy | Mumbai | ₹700 |
| `demo.nonveg@example.test` | nonveg | shellfish | Delhi | ₹900 |

Use each email with its matching `DEMO_*_PASSWORD`. The passwords are not checked into the repo.

## Run the app

Start the API from the repository root:

```bash
uv run uvicorn app.main:app --app-dir backend --reload
```

In another terminal:

```bash
cd apps/web
npm install
npm run dev
```

Open `http://localhost:5173`; the protected Genie chat is at `/genie`. Vite proxies `/api` to
`http://localhost:8000`. Set `LLM_API_KEY`, `LLM_BASE_URL`, and `AGENT_MODEL` to enable live replies.
`TRUSTED_APPROVAL_KEY` must be a 32+ character server-only value for high-value web orders; without
it, those orders fail closed. Never send this key to the browser or model.

## Chat and safety behavior

The original JSON `POST /api/agent/chat` and `/api/agent/confirm` routes remain available. The web
app uses `POST /api/agent/chat/stream` and `/api/agent/confirm/stream`, which return newline-delimited
JSON events for text deltas, tool names/status, and safe completion data. The visible trace omits
tool arguments. Backend confirmation IDs, bearer tokens, and keys are not included in the stream.

Web orders above ₹2,000 require two separate confirmations and trusted server approval. The MCP
tools expose no approval tool or argument, so **external MCP clients cannot complete orders above
₹2,000**. If trusted approval is unconfigured, web high-value orders also fail closed. Order preview
and placement recheck price, profile safety, budget, ownership, expiry, and cart changes.

Diet, allergen, and budget checks use structured fields in backend services. Unknown or unsupported
allergen metadata fails closed where required. Dataset names and descriptions are untrusted and do
not affect safety decisions. Declared allergen data cannot establish that a meal is free from
cross-contamination; verify ingredients with the restaurant.

Voice input uses browser speech recognition when available. Spoken replies use the browser's speech
synthesis engine and can be turned off in the chat. Supported voices vary by browser and operating
system.

## MCP access

The endpoint is `POST http://localhost:8000/mcp` with Streamable HTTP and a bearer token. Keep the
fixed path and eight contract tools unchanged. To get a token, log in through the web app or call the
existing `POST /api/auth/login` endpoint with a demo email and its environment-provided password:

```bash
curl -X POST http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"demo.veg@example.test","password":"<DEMO_VEG_PASSWORD>"}'
```

Copy the returned `access_token` into the MCP client's `Authorization: Bearer <token>` header.
Tokens expire according to `ACCESS_TOKEN_EXPIRE_MINUTES` (60 minutes by default). The public
`POST /api/eval/token` contract is unchanged and can also create evaluation credentials; it is not
the preferred demo login. MCP request setup, tools, and errors are documented in [docs/MCP.md](docs/MCP.md).

## Vercel Hobby and Neon

Live deployment: [https://twiggy-genie-tan-sigma.vercel.app/](https://twiggy-genie-tan-sigma.vercel.app/)

The proposed Vercel Services config in [vercel.json](vercel.json) builds `app` (FastAPI) and `web`
(Vite) separately. Public rewrites send API, MCP, health, and API documentation paths to FastAPI;
the catch-all serves the React app. Browser API requests remain same-origin. No service binding is
currently needed because the web client calls the public rewrite and the agent calls routes on its
own FastAPI service. Use a pooled Neon URL for runtime traffic and a direct URL for migrations.
Configure `MCP_PUBLIC_URL` and `MCP_SERVER_URL` with the exact deployment host. The current
simulator is a long-running worker and cannot run continuously on Vercel Hobby; see
[docs/VERCEL.md](docs/VERCEL.md) for environment variables, migration/import/seed commands,
serverless limits, and the items that still need a Vercel runtime smoke test.

## Verification

Run the requested checks from their respective directories:

```bash
UV_CACHE_DIR=/tmp/twiggy-uv-cache uv run pytest
cd apps/web && npm run build
```

The current `uv run pytest -q` run passed all **248 tests** against PostgreSQL 16, including
bounded provider retries, fallback selection, stream retry safety, scoring predicates, streaming
tool-trace safety and demo-seed idempotency. `npm run build` passed for the web app. The database
test suite wipes and recreates the schema in the separate `*_test` database. Gitleaks scanned the
working tree and 10 Git commits: it found no history leaks and flagged four generic API-key matches
in the local root and backend `.env` files. Those files were not edited.

## Evaluation

The intent set contains 40 cases. The live script can run at least 25 and writes detailed output to
`docs/EVALS.md`:

Terminal 1:

```bash
LLM_USAGE_LOG=usage.jsonl uv run uvicorn app.main:app --app-dir backend
```

Terminal 2:

```bash
uv run python scripts/run_evals.py --limit 25 --pause-seconds 10
```

Optional `--in-price` and `--out-price` values are USD per million tokens; omit them to report token
usage without inventing provider cost. The previous 25-intent run scored **10/25 (40%)** after
manually correcting one false negative; it had 8 provider/model failures and averaged 15.3 seconds.
The spaced rerun scored **13/25 (52%)** with the script's original scoring predicates and **18/25
(72%)** after five marked, manual scoring reclassifications. It recorded no model-unavailable
replies, averaged 43.8 seconds, and recorded 300,054 prompt tokens and 5,184 completion tokens.
The primary provider returned several HTTP 429 responses; the configured Gemini fallback returned
HTTP 200 responses for those requests. Cost was not calculated because token prices were not
supplied. The changed scoring predicates now
recognize generic no-match language, clarification requests without question punctuation, and
alternative offers; case 20's safe no-match response is valid under its price cap. Case 13 still
listed ₹124 desserts under a ₹150 cap without accounting for ₹40 delivery. The MCP menu result now
includes the configured fee, and a test verifies it. Case 5's ten portions conflict with its ₹400
profile budget; its backend budget rule stayed enforced. The prior and rerun replies, raw results,
classifications and manual reclassifications are in [docs/EVALS_PREVIOUS.md](docs/EVALS_PREVIOUS.md)
and [docs/EVALS.md](docs/EVALS.md).

## AI usage log

The table records development assistance noted in the project history. “Pending” means no human
review has been recorded; it is not a claim that a review happened.

| AI tool/model | Phase | Work recorded | Human review |
|---|---:|---|---|
| Claude (Claude Sonnet 5.5, web app) | 1 | Scaffolding, inspector, tests, docs | Pending |
| Claude (Claude Sonnet 5.5, web app) | 2 | Schema, migration, importer, auth, tests, docs | Pending |
| Claude (Claude Sonnet 5.5, web app) | 2 correction | Dataset audit, migration 0002, importer, tests | Pending |
| Claude (Claude Sonnet 5.6, web app) | 3–5 | Commerce, safety, MCP server, tests, docs | Pending |
| Copilot SDK (VS Code) | 6 | Genie agent, chat UI, migration and tests | Pending |
| OpenAI Codex (this work session) | 7 | Streaming chat/tool trace, demo seed, documentation, eval review and spoken replies | Pending |

## Useful references

- [API contract](docs/API_CONTRACT.md)
- [MCP guide](docs/MCP.md)
- [Agent constraints](docs/AGENT.md)
- [Database notes](docs/DATABASE.md)
- [Submission checklist](docs/SUBMISSION_CHECKLIST.md)
