<div align="center">

<img src="apps/web/public/assets/twiggy-logo.png" alt="Twiggy Genie logo" width="120">
&nbsp;&nbsp;&nbsp;
<img src="apps/web/src/genie-orb.svg" alt="Genie orb" width="100">

# Twiggy Genie

**Order food from any AI assistant, over MCP.**

[![Live demo](https://img.shields.io/badge/Live_demo-open-ff7402?style=for-the-badge)](https://twiggy-genie-tan-sigma.vercel.app/)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-Vite-61DAFB?logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-Streamable_HTTP-black)

[Voice](#-genie-speech-assistant) · [Try it](#try-it) · [Features](#features) · [MCP](#connect-over-mcp) · [Safety](#safety) · [Setup](#local-setup) · [Evals](#evaluation)

</div>

---

> *“Something spicy under ₹300, no peanuts, I’m vegetarian.”*

Twiggy Genie is a food ordering app with three parts: a commerce API, an authenticated MCP server, and **Genie**, a web agent that orders through the same MCP tools. Diet, allergen, budget and confirmation rules are enforced in backend code.

```mermaid
flowchart LR
    U([You]) --> W[Genie web app]
    W --> A[Agent]
    A --> M[MCP server /mcp]
    X([Claude, Cursor, Inspector]) --> M
    M --> S[Commerce services]
    W --> S
    S --> D[(PostgreSQL)]
```

## 🎙️ Genie Speech Assistant

**Just tell Genie. Genie places your order.**

| You | Genie |
|---|---|
| “Spicy veg food under ₹300” | Finds matching dishes and reads them out |
| “Add the first one” | Adds it and reads the total and delivery time |
| “Yes” | Places the order |

- **Hands-free:** it listens, answers aloud and listens again.
- **Interrupt any time:** tap the mic while Genie is talking.
- **Safe:** nothing is ordered until you say “yes” or press the button. Orders above ₹2,000 ask twice.
- **To finish:** say “goodbye” or press **End**.
- **English and Hindi:** switch languages during voice mode; Hinglish requests are supported.
- **Dish names:** close voice-recognition errors can be corrected using dishes already shown in chat.
- **Voice:** prefers a lower-pitched matching voice when the browser provides one.

Voice needs a browser with speech recognition. Chrome is recommended. Where it is missing, the mic is hidden and typing works as usual.

## Try it

Open the [live demo](https://twiggy-genie-tan-sigma.vercel.app/) and sign in with a demo account.

| Email | Password | Diet | Allergen | City | Budget |
|---|---|---|---|---|---:|
| `demo.veg@example.test` | `ADD_PASSWORD` | Veg | Peanuts | Pune | ₹500 |
| `demo.jain@example.test` | `ADD_PASSWORD` | Jain | Dairy | Mumbai | ₹700 |
| `demo.nonveg@example.test` | `ADD_PASSWORD` | Non-veg | Shellfish | Delhi | ₹900 |

Then ask Genie:

- “Spicy veg food under ₹300”
- “Show me biryani places”
- “Jain food without onion or garlic”

## Features

| Feature | Status |
|---|---|
| Sign up, log in, profile and addresses | ✅ Done |
| Restaurant and menu search with filters and ETA | ✅ Done |
| Cart, budget, preview, confirmation, order lifecycle | ✅ Done |
| Diet and allergen checks | ✅ Done |
| MCP server with the eight required tools | ✅ Done |
| Genie chat with streaming replies, tool trace and live bill | ✅ Done |
| Hands-free voice input and spoken replies (browser APIs) | ✅ Done |
| Preference memory from past orders | ⛔ Not built |
| Live order tracking pushed into chat | ⛔ Not built (see Orders page) |

## Connect over MCP

Endpoint: `POST https://twiggy-genie-tan-sigma.vercel.app/mcp` (Streamable HTTP with a bearer token).

**1. Get a test token**

```bash
curl -X POST https://twiggy-genie-tan-sigma.vercel.app/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Pune","budget":500}'
```

**2. Add it to your client** as `Authorization: Bearer <token>`.

| Tool | What it does |
|---|---|
| `search_restaurants` | Find restaurants by city, cuisine, rating, price, spice and ETA |
| `get_menu` | List dishes that fit your diet and allergens |
| `add_to_cart` | Add or remove dishes |
| `view_cart` | Items, fee, total and remaining budget |
| `preview_order` | Final check; returns a `confirmation_id` |
| `place_order` | Requires a valid, unexpired `confirmation_id` |
| `track_order` | Order status and history |
| `cancel_order` | Cancel before it is out for delivery |

More detail: [docs/MCP.md](docs/MCP.md).

## Safety

- **No order without a preview.** The confirmation ID is single-use and expires. The web agent is never given `place_order`.
- **Allergen and diet rules fail closed.** They read structured fields only.
- **Injected text is not trusted.** Restaurant names and descriptions never affect safety decisions.
- **Orders above ₹2,000** need a second confirmation in the web app. External MCP clients cannot complete them.
- **Chat can only tighten restrictions.** Removing an allergy or relaxing a diet is done on the account page.

Allergen data is as declared by the dataset. It is not a guarantee against cross-contamination.

## Local setup

You need Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js, PostgreSQL 16 (or Docker) and an OpenAI-compatible model key.

```bash
uv sync
cp .env.example .env      # set database, JWT_SECRET, model and demo passwords
docker compose up -d db
uv run alembic upgrade head
PYTHONPATH=backend uv run python -m app.cli.import_dataset --apply
uv run python scripts/seed_demo_accounts.py
```

Run the API, then the web app in a second terminal:

```bash
uv run uvicorn app.main:app --app-dir backend --reload
```

```bash
cd apps/web && npm install && npm run dev
```

Open `http://localhost:5173`. To run the order simulator locally:

```bash
PYTHONPATH=backend uv run python -m app.cli.run_order_simulator
```

On the hosted demo there is no background worker, so order status advances when the order is read.

## Tests

```bash
uv run pytest
cd apps/web && npm run build
```

257 tests pass on PostgreSQL 16. Set `TEST_DATABASE_URL` to a separate database ending in `_test`, because the tests wipe it.

## Evaluation

25 of the 40 sample intents, run end to end:

| Metric | Result |
|---|---|
| Task success, raw script score | **13/25 (52%)** |
| Task success after 5 manual scoring corrections | **18/25 (72%)** |
| Average tool calls | 2.1 |
| Average latency | 43.8 s (includes provider rate-limit retries) |
| Tokens | 300,054 prompt, 5,184 completion |
| Cost | Not calculated |
| Constraint violations | Not yet counted separately |

Known failure: in case 13 the agent suggested ₹124 desserts under a ₹150 cap and forgot the ₹40 delivery fee. The menu tool result now states the fee.

```bash
uv run python scripts/run_evals.py --limit 25 --pause-seconds 10
```

Full replies: [docs/EVALS.md](docs/EVALS.md) and [docs/EVALS_PREVIOUS.md](docs/EVALS_PREVIOUS.md).

## AI usage log

| Tool | Work |
|---|---|
| Claude Sonnet 5.5 | Scaffolding, dataset inspector, schema, migrations, importer, auth, tests, docs |
| Claude Sonnet 5.6 | Commerce, safety, MCP server, tests, docs; review, security fixes and this README |
| Copilot SDK (VS Code) | Genie agent, chat UI, migration and tests |
| OpenAI Codex | Streaming, demo seed, documentation, eval review, spoken replies |

## Docs

[Architecture](ARCHITECTURE.md) · [API contract](docs/API_CONTRACT.md) · [MCP guide](docs/MCP.md) · [Agent](docs/AGENT.md) · [Database](docs/DATABASE.md) · [Vercel](docs/VERCEL.md)
