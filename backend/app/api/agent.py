"""Authenticated Genie endpoints. Identity comes only from the bearer token."""
import json
import re
import uuid
import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select

from app.agent.llm_client import AgentSettings, get_agent_settings, get_llm
from app.agent.orchestrator import run_turn
from app.api.dependencies import CurrentUser, DbSession, Now, bearer
from app.models import Conversation, ConversationMessage, UserAddress, UserProfile

router = APIRouter(prefix="/api/agent", tags=["agent"])
HISTORY = 20
Token = Annotated[HTTPAuthorizationCredentials, Depends(bearer)]
Settings = Annotated[AgentSettings, Depends(get_agent_settings)]
LLM = Annotated[object, Depends(get_llm)]


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: uuid.UUID | None = None
    message: str = Field(min_length=1, max_length=2000)


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: uuid.UUID
    preview_id: str = Field(min_length=1, max_length=100)


def _owned(session, user, conversation_id, lock=False) -> Conversation:
    query = select(Conversation).where(
        Conversation.id == conversation_id, Conversation.user_id == user.id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    found = session.scalar(query)
    if found is None:
        raise HTTPException(404, "Conversation not found")
    return found


def _messages(session, conversation_id) -> list[ConversationMessage]:
    return list(session.scalars(select(ConversationMessage).where(
        ConversationMessage.conversation_id == conversation_id)
        .order_by(ConversationMessage.seq)))


def _replay(rows) -> list[dict]:
    """Rebuild tool results as tool messages so references like "the first one" resolve."""
    history: list[dict] = []
    for row in rows[-HISTORY:]:
        if row.calls:
            ids = [f"h{row.seq}_{n}" for n in range(len(row.calls))]
            history.append({"role": "assistant", "content": None, "tool_calls": [
                {"id": i, "type": "function", "function": {
                    "name": c["tool"], "arguments": json.dumps(c["arguments"])}}
                for i, c in zip(ids, row.calls)]})
            history += [{"role": "tool", "tool_call_id": i,
                         "content": json.dumps(c["result"], ensure_ascii=False)}
                        for i, c in zip(ids, row.calls)]
        history.append({"role": row.role, "content": row.content})
    return history


def _pending_view(pending):
    return pending and {k: pending[k] for k in ("preview_id", "expires_at", "high_value")}


def _turn(session, user, conversation_id, message, preview_id, token, settings, llm, now,
          emit=None):
    if not settings.agent_enabled:
        raise HTTPException(503, "Genie is disabled")
    if conversation_id is None:
        conversation = Conversation(user_id=user.id, title=message[:80])
        session.add(conversation)
        session.flush()
    conversation = _owned(session, user, conversation_id or conversation.id, lock=True)
    pending = conversation.pending
    if preview_id is not None and (not pending or pending["preview_id"] != preview_id):
        raise HTTPException(409, "That preview is no longer current; preview the order again")
    conversation.pending = None  # Claim it: any new turn retires the old preview.
    conversation.updated_at = now
    rows = _messages(session, conversation.id)
    seq = rows[-1].seq if rows else 0
    session.add(ConversationMessage(
        conversation_id=conversation.id, seq=seq + 1, role="user", content=message))
    history = _replay(rows)
    profile = session.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    address = session.scalar(select(UserAddress).where(
        UserAddress.user_id == user.id, UserAddress.is_default))
    city = address.city if address else profile.city if profile else None
    about = f"city={city}, saved_address={'yes' if address else 'no'}"  # City only, no street.
    if profile is not None:
        about += (f", diet={profile.diet}, allergens={profile.allergens}, "
                  f"budget={profile.default_budget}")
    cid = conversation.id
    session.commit()  # Release locks: the MCP tools lock the user's rows themselves.

    out = run_turn(settings=settings, token=token, llm=llm, history=history, message=message,
                   pending=pending, confirmed_click=preview_id is not None, profile=about, now=now,
                   emit=emit)

    conversation = _owned(session, user, cid, lock=True)
    conversation.pending = out["pending"]
    last = session.scalar(select(func.max(ConversationMessage.seq)).where(
        ConversationMessage.conversation_id == cid))
    session.add(ConversationMessage(conversation_id=cid, seq=last + 1, role="assistant",
                                    content=out["message"], calls=out["calls"] or None))
    session.commit()
    return {"conversation_id": cid, "message": out["message"], "status": out["status"],
            "data": out["calls"], "pending": _pending_view(out["pending"])}


def _event(value: dict) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n"


_SENSITIVE_KEY = re.compile(r"(?:password|secret|token|api[_-]?key|confirmation[_-]?id)", re.I)
_SENSITIVE_VALUE = re.compile(r"(?i)(\bBearer\s+\S+|\bsk-[A-Za-z0-9_-]{12,}|\beyJ[A-Za-z0-9_-]{20,}|\b[A-Za-z0-9_-]{40,}\b)")


def _safe_stream_data(calls: list[dict]) -> list[dict]:
    def clean(value):
        if isinstance(value, dict):
            return {key: clean(item) for key, item in value.items()
                    if not _SENSITIVE_KEY.search(str(key)) and key != "arguments"}
        if isinstance(value, list):
            return [clean(item) for item in value]
        if isinstance(value, str):
            return _SENSITIVE_VALUE.sub("[redacted]", value)
        return value

    return [{"tool": call.get("tool"), "result": clean(call.get("result", {}))}
            for call in calls]


def _stream_response(session, user, conversation_id, message, preview_id, token, settings, llm,
                     now):
    queue: asyncio.Queue[dict | None] = asyncio.Queue()
    loop = asyncio.get_running_loop()
    streamed_text = False

    def publish(item: dict) -> None:
        nonlocal streamed_text
        if item.get("type") in {"text", "replace"} and isinstance(item.get("text"), str):
            item = {**item, "text": _SENSITIVE_VALUE.sub("[redacted]", item["text"])}
        if item.get("type") == "text":
            streamed_text = True
        loop.call_soon_threadsafe(queue.put_nowait, item)

    async def generate():
        task = asyncio.create_task(asyncio.to_thread(
            _turn, session, user, conversation_id, message, preview_id,
            token.credentials, settings, llm, now, publish))
        try:
            while True:
                get_event = asyncio.create_task(queue.get())
                done, _ = await asyncio.wait({get_event, task}, return_when=asyncio.FIRST_COMPLETED)
                if get_event in done:
                    item = get_event.result()
                    if item is not None:
                        yield _event(item)
                    continue
                get_event.cancel()
                result = await task
                reply_text = result["message"]
                if not streamed_text:
                    for offset in range(0, len(reply_text), 80):
                        safe_text = _SENSITIVE_VALUE.sub("[redacted]", reply_text[offset:offset + 80])
                        yield _event({"type": "text", "text": safe_text})
                yield _event({"type": "done", "conversation_id": str(result["conversation_id"]),
                              "status": result["status"], "pending": result["pending"],
                              "data": _safe_stream_data(result["data"])})
                break
        except Exception:
            yield _event({"type": "error", "message": "The chat request failed."})

    return StreamingResponse(generate(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/chat/stream")
async def stream_chat(body: ChatRequest, user: CurrentUser, session: DbSession, now: Now,
                      token: Token, settings: Settings, llm: LLM):
    """NDJSON stream of safe tool status events and the assistant reply."""
    return _stream_response(session, user, body.conversation_id, body.message, None,
                            token, settings, llm, now)


@router.post("/confirm/stream")
async def stream_confirm(body: ConfirmRequest, user: CurrentUser, session: DbSession, now: Now,
                         token: Token, settings: Settings, llm: LLM):
    """Stream the trusted confirmation flow without exposing its backend confirmation ID."""
    return _stream_response(session, user, body.conversation_id, "Confirm order", body.preview_id,
                            token, settings, llm, now)


@router.post("/chat")
def chat(body: ChatRequest, user: CurrentUser, session: DbSession, now: Now, token: Token,
         settings: Settings, llm: LLM):
    return _turn(session, user, body.conversation_id, body.message, None, token.credentials,
                 settings, llm, now)


@router.post("/confirm")
def confirm(body: ConfirmRequest, user: CurrentUser, session: DbSession, now: Now, token: Token,
            settings: Settings, llm: LLM):
    """The Confirm button. Bound to the exact preview the user was shown."""
    return _turn(session, user, body.conversation_id, "Confirm order", body.preview_id,
                 token.credentials, settings, llm, now)


@router.get("/conversations")
def conversations(user: CurrentUser, session: DbSession):
    rows = session.scalars(select(Conversation).where(Conversation.user_id == user.id)
                           .order_by(Conversation.updated_at.desc()).limit(50))
    return [{"conversation_id": c.id, "title": c.title} for c in rows]


@router.get("/conversations/{conversation_id}")
def history(conversation_id: uuid.UUID, user: CurrentUser, session: DbSession):
    conversation = _owned(session, user, conversation_id)
    return {"conversation_id": conversation.id, "pending": _pending_view(conversation.pending),
            "messages": [{"role": m.role, "message": m.content, "data": m.calls or []}
                         for m in _messages(session, conversation.id)]}


@router.delete("/conversations", status_code=204)
def delete_all_conversations(user: CurrentUser, session: DbSession):
    session.execute(delete(Conversation).where(Conversation.user_id == user.id))
    session.commit()


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: uuid.UUID, user: CurrentUser, session: DbSession):
    session.delete(_owned(session, user, conversation_id))
    session.commit()
