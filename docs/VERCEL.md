# Vercel Hobby and Neon

## Deployment shape

Vercel detects the FastAPI entry point from `[tool.vercel]` in `pyproject.toml`. Its build script
installs the web lockfile and builds Vite into `apps/web/dist`; `vercel.json` includes those files
with the Python Function. The existing FastAPI app serves `/`, `/genie`, and `/assets`, and handles
the `/api/*` routes and exact `/mcp` path. React uses `HashRouter`, so client routes do not need
fallback rewrites. The API, MCP endpoint, and frontend stay on one origin.

The app's MCP transport is stateless Streamable HTTP. Set both `MCP_PUBLIC_URL` and `MCP_SERVER_URL`
to the deployed HTTPS `/mcp` URL. `MCP_PUBLIC_URL` supplies the exact Host and Origin accepted by
the transport security checks; no wildcard hosts or origins are allowed. Set `MCP_ALLOWED_HOSTS`
and `MCP_ALLOWED_ORIGINS` only for additional custom domains or browser clients. Configure
environment-specific values for Preview URLs because each hostname must be allowed explicitly.

Vercel's Python runtime supports FastAPI ASGI and streaming responses. This repo uses NDJSON
`StreamingResponse` endpoints. Hobby Functions have a maximum 300-second invocation duration,
including time spent streaming; a slow model/tool call can therefore end in a timeout. The app
does not use a Vercel Edge runtime.

## Vercel environment variables

Add these in Vercel Project Settings for Production and Preview as needed. Do not commit them or
put them in `.env`.

| Variable | Required | Value |
|---|---|---|
| `DATABASE_URL` | Yes | Neon **pooled** URI using SQLAlchemy's `postgresql+psycopg://` driver name, pooled hostname ending `-pooler`, and SSL enabled. |
| `JWT_SECRET` | Yes | Unique random value at least 32 characters. |
| `APP_ENV` | Yes | `production` |
| `MCP_PUBLIC_URL` | Yes | Exact `https://<deployment-host>/mcp` for that environment. |
| `MCP_SERVER_URL` | Yes for agent tools | Exact same-origin `https://<deployment-host>/mcp`; the local default points at `127.0.0.1` and will not work on Vercel. |
| `LLM_API_KEY` | For live AI | Secret for the primary OpenAI-compatible provider. |
| `AGENT_MODEL` | For live AI | Model identifier accepted by that provider. |
| `TRUSTED_APPROVAL_KEY` | For high-value web orders | Unique random value at least 32 characters. If absent, web orders above ₹2,000 remain fail-closed. |

`LLM_BASE_URL` is optional and defaults to the existing Groq endpoint. The fallback provider is
optional: configure all of `LLM_FALLBACK_API_KEY`, `LLM_FALLBACK_BASE_URL`, and
`LLM_FALLBACK_MODEL` together. `CORS_ORIGINS` is only needed for a browser client hosted on a
different origin; same-origin Vercel hosting does not need it. For cross-origin `/mcp` clients,
also add their exact origins to `MCP_ALLOWED_ORIGINS`.

Use Neon's pooled connection string for the runtime because Vercel scales function instances and
Neon's pooler is designed for serverless connections. Convert the URI scheme from Neon Console's
`postgresql://` to `postgresql+psycopg://` for this app. Keep a separate **direct** Neon URL for
schema migrations. The app uses short database transactions and does not depend on session-level
settings or advisory locks.

## Migrate and seed

Run these from the repository root in a shell with `uv` and Node/npm installed. Put actual Neon URLs
and demo passwords in the shell environment or a secret manager; the placeholders below are not
usable credentials. These commands do not modify `.env`.

Apply migrations with the Neon direct URL:

```bash
DATABASE_URL='postgresql+psycopg://ROLE:PASSWORD@DIRECT-ENDPOINT/DB?sslmode=require' \
  UV_CACHE_DIR=/tmp/twiggy-uv-cache uv run alembic upgrade head
```

Load the catalogue dataset before seeding accounts. The dataset is not included in Git; place the
provided source files under `data/source/`, then run:

```bash
DATABASE_URL='postgresql+psycopg://ROLE:PASSWORD@DIRECT-ENDPOINT/DB?sslmode=require' \
  UV_CACHE_DIR=/tmp/twiggy-uv-cache uv run python -m app.cli.import_dataset --apply
```

Seed the three demo users with the Neon pooled URL and three distinct passwords:

```bash
DATABASE_URL='postgresql+psycopg://ROLE:PASSWORD@HOST-pooler/DB?sslmode=require' \
DEMO_VEG_PASSWORD='...' DEMO_JAIN_PASSWORD='...' DEMO_NONVEG_PASSWORD='...' \
  UV_CACHE_DIR=/tmp/twiggy-uv-cache uv run python scripts/seed_demo_accounts.py
```

Migrations and seeding are operator-run commands. Do not run them on every Vercel request or add
them to the Vercel build command. The seed is idempotent and does not overwrite passwords on
existing demo accounts.

## Order simulator limitation

`run_order_simulator` is a forever-running loop that polls every two seconds and advances orders
through 5/10/15/20-second delays. A Vercel Function cannot keep that process running between
requests. Current Hobby Schedules run no more frequently than every 15 minutes and have a
15-minute jitter window (with up to 5,000 runs per billing period); the legacy Cron Jobs feature
is limited to daily runs. Neither can preserve these timings. No schedule was configured: it would
falsely imply that order status progression works as designed.
The CLI's `--once` mode can perform one tick when run by an external operator, but automatic order
progression needs an always-on worker or a different durable scheduling design.

## What remains to verify or could break

- No Vercel deployment or Vercel-runtime build was run. Local tests exercise the FastAPI app and
  ASGI streaming, not Vercel's bundler, CDN promotion, function lifecycle, or live Neon networking.
- If `apps/web/dist/index.html` is absent from the function bundle, the root route returns 503;
  `includeFiles` is present to address the computed `FileResponse` path.
- The Vercel Python bundle includes the application's runtime package and static assets. A bundle
  size limit, a Vercel build-command change, or changes to Vercel's FastAPI static-file handling
  could prevent the build or asset serving.
- Leaving `MCP_SERVER_URL` on its local default breaks Genie tool calls. A mismatched MCP URL,
  Host, or Origin fails closed at `/mcp`.
- A missing Neon schema, invalid pooled URL, exhausted Neon pool, or wrong SSL/driver URI causes
  database-backed routes to fail. Keep migration commands on a direct connection and runtime on
  the pooled connection.
- Vercel can terminate an invocation after 300 seconds, including an active stream. Provider
  delays and long MCP tool loops can exceed that window.
- There is no automatic order simulator on Hobby. Orders can remain in `PLACED` until an external
  worker or operator advances them.
- Missing catalogue data produces empty restaurant/menu results; the dataset must be imported
  separately into Neon.
- `npm ci` completed and the Vite build passed, but npm reported two dependency advisories (one
  moderate, one high). They were not changed as part of hosting configuration.

## References

- [Vercel FastAPI](https://vercel.com/docs/frameworks/backend/fastapi)
- [Vercel Python runtime](https://vercel.com/docs/functions/runtimes/python)
- [Vercel Function duration](https://vercel.com/docs/functions/configuring-functions/duration)
- [Vercel Hobby plan](https://vercel.com/docs/plans/hobby)
- [Neon connection pooling](https://neon.com/docs/connect/connection-pooling)
- [Vercel background workers](https://vercel.com/kb/guide/background-workers-on-vercel)
- [Vercel Schedules limits](https://vercel.com/docs/schedules/limits)
