"""Genie over real HTTP and the real MCP client, with a scripted (not live) model."""
import json
import socket
import threading
import time
from datetime import timedelta

import httpx
import pytest
import uvicorn
from commerce_helpers import NOON, seed
from sqlalchemy import func, select

from app.agent.llm_client import AgentSettings, get_agent_settings, get_llm
from app.api.dependencies import get_now
from app.core.config import CommerceSettings, get_commerce_settings
from app.models import Order

KEY = "k" * 40


class ScriptedLLM:
    """A user message "<tool> <json>" requests that tool; any other text is just answered."""

    def complete(self, messages, tools):
        last = messages[-1]
        name, _, args = last["content"].partition(" ")
        if last["role"] != "user" or not args.startswith("{"):
            return {"content": "ok"}
        return {"tool_calls": [{"id": "1", "type": "function",
                                "function": {"name": name, "arguments": args}}]}


@pytest.fixture
def genie(session):
    from app.main import create_app

    seed(session)
    app = create_app()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    app.dependency_overrides[get_agent_settings] = lambda: AgentSettings(
        mcp_server_url=f"{url}/mcp")
    app.dependency_overrides[get_commerce_settings] = lambda: CommerceSettings(
        _env_file=None, trusted_approval_key=None)
    app.dependency_overrides[get_llm] = ScriptedLLM
    app.dependency_overrides[get_now] = lambda: NOON
    server = uvicorn.Server(uvicorn.Config(app, port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield app, url
    server.should_exit = True
    thread.join(10)


class User:
    def __init__(self, url, budget=500):
        body = {"diet": "nonveg", "allergens": [], "city": "Pune", "budget": budget}
        token = httpx.post(f"{url}/api/eval/token", json=body).json()["token"]
        self.http = httpx.Client(base_url=url, headers={"Authorization": f"Bearer {token}"},
                                 timeout=30)
        self.cid = None

    def say(self, message):
        reply = self.http.post("/api/agent/chat", json={
            "conversation_id": self.cid, "message": message})
        assert reply.status_code == 200, reply.text
        self.cid = reply.json()["conversation_id"]
        return reply.json()

    def tool(self, name, **args):
        return self.say(f"{name} {json.dumps(args)}")


def orders(session):
    session.rollback()
    return session.scalar(select(func.count()).select_from(Order))


def ready(user, quantity=1, dish="D0001"):
    user.tool("add_to_cart", dish_id=dish, quantity=quantity)
    return user.tool("preview_order")


def test_preview_then_yes_places_one_order(genie, session):
    user = User(genie[1])
    preview = ready(user)
    assert preview["pending"] and orders(session) == 0
    assert "confirmation_id" not in json.dumps(preview)
    assert "Order placed" in user.say("Yes, confirm.")["message"]
    user.say("yes")
    assert orders(session) == 1


@pytest.mark.parametrize("between", ["no", "maybe", "add one more"])
def test_other_replies_retire_the_preview(genie, session, between):
    user = User(genie[1])
    ready(user)
    assert user.say(between)["pending"] is None
    user.say("yes")
    assert orders(session) == 0


def test_model_cannot_place_order(genie, session):
    user = User(genie[1])
    ready(user)
    reply = user.tool("place_order", confirmation_id="x" * 30)
    assert reply["data"] == [] and orders(session) == 0


def test_button_is_bound_to_owner_and_preview(genie, session):
    user, other = User(genie[1]), User(genie[1])
    pending = ready(user)["pending"]
    body = {"conversation_id": user.cid, "preview_id": pending["preview_id"]}
    assert other.http.post("/api/agent/confirm", json=body).status_code == 404
    assert other.http.get(f"/api/agent/conversations/{user.cid}").status_code == 404
    wrong = body | {"preview_id": "wrong"}
    assert user.http.post("/api/agent/confirm", json=wrong).status_code == 409
    assert user.http.post("/api/agent/confirm", json=body).status_code == 200
    assert orders(session) == 1


def test_expired_preview(genie, session):
    user = User(genie[1])
    ready(user)
    genie[0].dependency_overrides[get_now] = lambda: NOON + timedelta(seconds=301)
    assert "expired" in user.say("yes")["message"]
    assert orders(session) == 0


def test_high_value_is_refused_without_trusted_approval(genie, session):
    user = User(genie[1], budget=100000)
    assert ready(user, 7, "D0003")["pending"]["high_value"]
    assert "confirm again" in user.say("yes")["message"]  # First yes only asks again.
    assert orders(session) == 0
    assert "approval failed" in user.say("yes")["message"]  # No trusted key configured.
    assert orders(session) == 0


def test_high_value_requires_two_yes_and_trusted_approval(genie, session, monkeypatch):
    app, url = genie
    def trusted_settings():
        return CommerceSettings(_env_file=None, trusted_approval_key=KEY)

    app.dependency_overrides[get_commerce_settings] = trusted_settings
    monkeypatch.setattr("app.agent.orchestrator.get_commerce_settings", trusted_settings)
    user = User(url, budget=100000)
    assert ready(user, 7, "D0003")["pending"]["high_value"]
    assert "confirm again" in user.say("yes")["message"]
    assert orders(session) == 0
    assert "Order placed" in user.say("yes")["message"]
    assert orders(session) == 1


def test_history_and_auth(genie):
    user = User(genie[1])
    user.tool("get_menu", restaurant_id="R001")
    saved = user.http.get(f"/api/agent/conversations/{user.cid}").json()
    assert [m["role"] for m in saved["messages"]] == ["user", "assistant"]
    assert httpx.post(f"{genie[1]}/api/agent/chat", json={"message": "hi"}).status_code == 401


def test_stream_chat_has_safe_tool_trace_and_reply(genie):
    user = User(genie[1])
    with user.http.stream("POST", "/api/agent/chat/stream", json={
            "message": 'get_menu {"restaurant_id":"R001"}'}) as response:
        assert response.status_code == 200
        events = [json.loads(line) for line in response.iter_lines() if line]
    assert [e["status"] for e in events if e["type"] == "tool"] == ["running", "completed"]
    assert events[-1]["type"] == "done"
    assert any(e["type"] == "text" for e in events)
    streamed = "".join(e.get("text", "") for e in events)
    wire = json.dumps(events)
    assert "confirmation_id" not in wire
    assert "Bearer " not in wire


def test_stream_confirmation_never_emits_backend_confirmation_id(genie):
    user = User(genie[1])
    preview = ready(user)
    with user.http.stream("POST", "/api/agent/confirm/stream", json={
            "conversation_id": user.cid, "preview_id": preview["pending"]["preview_id"]}) as response:
        events = [json.loads(line) for line in response.iter_lines() if line]
    wire = json.dumps(events)
    assert "confirmation_id" not in wire
    assert "Bearer " not in wire
    assert any(e.get("name") == "place_order" for e in events)
