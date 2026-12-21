# Genie web agent (Phase 6)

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
  (bound to that preview), places the order. Any other turn retires the preview.
- The preview is claimed before placement, so it is never retried automatically.
- The backend still rejects expired or changed previews.

## High value
Orders above the threshold are refused in chat. The web agent has no trusted approval step and
never reads `TRUSTED_APPROVAL_KEY`.

## Safeguards
Tool names and arguments are checked against the discovered schemas, calls per turn are capped,
`cancel_order` needs "cancel" in the user's message, and the UI renders all data as text.

## Errors
A failed model or MCP call is reported as a failure. `add_to_cart` and `cancel_order` are not repeated.

## Tests
    uv run pytest          # integration tests need TEST_DATABASE_URL (PostgreSQL 16)

The model is scripted in tests; no live provider has been tested.

## Known limitations
- No high-value approval flow in the web UI.
- No cart removal (no MCP tool), no rate limiting, no streaming.
- The pending confirmation ID is stored in `conversations.pending` until used or retired.
- Concurrent turns in one conversation are not serialised beyond the preview claim.
- The agent calls its own server over HTTP and holds a worker thread; not load tested.
- If a turn fails mid-way, tool actions already done are not recorded in history.
- The model's free text can be wrong; the result tables and server-written order messages are authoritative.
