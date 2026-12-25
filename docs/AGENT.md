# Genie web agent (Phase 6 and streaming extension)

```
Browser /genie -> POST /api/agent/chat | /confirm -> orchestrator -> LLM (OpenAI-compatible)
                                                        |
                                                        v
                                     MCP client -> POST /mcp (user's bearer) -> services -> PostgreSQL
```

## Setup
Set `LLM_API_KEY`, `AGENT_MODEL` (a tool-calling model) and, if needed, `LLM_BASE_URL`.
`MCP_SERVER_URL` must point at this server's `/mcp` (the user's token is sent there).

    uv run alembic upgrade head
    uv run uvicorn app.main:app --app-dir backend --port 8000

Open http://localhost:8000/genie and sign in with a registered email account.

## Confirmation
- The model is never given `place_order`.
- `preview_order` ends the turn. The server writes the summary and keeps the confirmation ID.
- Only the next message, matching a strict whole-message phrase list, or the Confirm button
  (bound to that preview), confirms a standard order. Any other turn retires the preview.
- High-value orders require a second affirmative message or Confirm click, after restating the exact
  total. The preview remains bound to the same confirmation.
- The preview is claimed before placement, so it is never retried automatically.
- The backend still rejects expired or changed previews.

## High value
The web agent submits the second confirmation to the trusted approval endpoint using the server-only
`TRUSTED_APPROVAL_KEY`. If the key is unset or the second confirmation fails, the order is not
placed. MCP tools do not approve high-value orders.

## Safeguards
Tool names and arguments are checked against the discovered schemas, calls per turn are capped,
`cancel_order` needs "cancel" in the user's message, and the UI renders all data as text.

## Errors
A failed model or MCP call is reported as a failure. `add_to_cart` and `cancel_order` are not repeated.

## Tests
    uv run pytest          # integration tests need TEST_DATABASE_URL (PostgreSQL 16)

The model is scripted in tests. The OpenAI-compatible adapter supports streamed text and tool-call
deltas for the NDJSON routes; live provider behavior still needs evaluation.

## Known limitations
- The backend cannot prove that a human was asked again; only the trusted web orchestration layer
  can record high-value approval. MCP clients remain unable to approve such orders.
- No rate limiting. Streaming is one-way NDJSON and is not load tested.
- The pending confirmation ID is stored in `conversations.pending` until used or retired.
- Concurrent turns in one conversation are not serialised beyond the preview claim.
- The agent calls its own server over HTTP and holds a worker thread; not load tested.
- If a turn fails mid-way, tool actions already done are not recorded in history.
- The model's free text can be wrong; the result tables and server-written order messages are authoritative.
