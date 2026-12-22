"""HTTP layer through the real orchestrator and Ollama client; only Ollama's network is mocked."""

import json
from types import SimpleNamespace

import httpx
import pytest

from app.brain.context_manager import ContextManager
from app.brain.orchestrator import Orchestrator
from app.config import Settings
from app.main import create_app
from tests.helpers import RecordingEvents, ndjson, ollama_client

DONE = {"done": True, "prompt_eval_count": 4, "eval_count": 2, "eval_duration": 1_000_000_000}


def make_app(handler, **client_kwargs):
    llm = ollama_client(handler, **client_kwargs)
    events = RecordingEvents()
    orchestrator = Orchestrator(llm, ContextManager(), events)
    app = create_app(Settings(_env_file=None))
    app.state.services = SimpleNamespace(llm=llm, orchestrator=orchestrator, events=events)
    return app, events


def client_for(app):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def ollama_ok(request):
    if request.url.path == "/api/tags":
        return httpx.Response(200, json={"models": [{"name": "qwen3:8b"}]})
    body = ndjson(
        {"message": {"role": "assistant", "thinking": "..."}, "done": False},
        {"message": {"role": "assistant", "content": "Szia, "}, "done": False},
        {"message": {"role": "assistant", "content": "Világ!"}, "done": False},
        DONE,
    )
    return httpx.Response(200, content=body)


async def test_chat_returns_answer_and_streams_events():
    app, events = make_app(ollama_ok)
    async with client_for(app) as client:
        response = await client.post("/api/chat", json={"text": "Szia!"})
    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "Szia, Világ!" and body["cancelled"] is False
    assert len(body["conversation_id"]) == 36
    assert [e.payload["text"] for e in events.events if e.type.value == "assistant_delta"] == [
        "Szia, ",
        "Világ!",
    ]


async def test_conversation_id_keeps_context_across_requests():
    seen = []

    def handler(request):
        if request.url.path == "/api/chat":
            seen.append(json.loads(request.content)["messages"])
        return ollama_ok(request)

    app, _ = make_app(handler)
    async with client_for(app) as client:
        first = (await client.post("/api/chat", json={"text": "egy"})).json()
        await client.post(
            "/api/chat", json={"text": "kettő", "conversation_id": first["conversation_id"]}
        )
    assert [m["role"] for m in seen[1]] == ["system", "user", "assistant", "user"]


@pytest.mark.parametrize(
    "payload", [{}, {"text": ""}, {"text": "x" * 20001}, {"text": "hi", "conversation_id": "a b"}]
)
async def test_invalid_requests_are_422(payload):
    app, _ = make_app(ollama_ok)
    async with client_for(app) as client:
        assert (await client.post("/api/chat", json=payload)).status_code == 422


async def test_ollama_down_is_503_with_stable_error_code():
    def down(request):
        raise httpx.ConnectError("refused")

    app, events = make_app(down)
    async with client_for(app) as client:
        response = await client.post("/api/chat", json={"text": "Szia"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "llm_unavailable"
    assert events.states()[-1] == "IDLE"


async def test_missing_model_is_503_with_pull_command():
    app, _ = make_app(lambda r: httpx.Response(404, json={"error": "model 'qwen3:8b' not found"}))
    async with client_for(app) as client:
        response = await client.post("/api/chat", json={"text": "Szia"})
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "model_not_installed" and "ollama pull qwen3:8b" in error["message"]


async def test_message_longer_than_context_is_413():
    app, _ = make_app(ollama_ok)
    async with client_for(app) as client:
        response = await client.post("/api/chat", json={"text": "x" * 7000})
    assert response.status_code == 413 and response.json()["error"]["code"] == "message_too_long"


async def test_health_reports_three_states():
    app, _ = make_app(ollama_ok)
    async with client_for(app) as client:
        body = (await client.get("/api/health")).json()
    assert body == {
        "status": "ok",
        "llm": "available",
        "model": {"name": "qwen3:8b", "installed": True},
        "limits": {"max_message_chars": 6000},
    }

    app, _ = make_app(lambda r: httpx.Response(200, json={"models": []}))
    async with client_for(app) as client:
        body = (await client.get("/api/health")).json()
    assert body["llm"] == "model_missing" and body["model"]["installed"] is False
    assert body["detail"] == "Run: ollama pull qwen3:8b"

    def down(request):
        raise httpx.ConnectError("refused")

    app, _ = make_app(down)
    async with client_for(app) as client:
        body = (await client.get("/api/health")).json()
    assert body["llm"] == "unavailable" and body["model"]["installed"] is None


async def test_cancel_with_nothing_running():
    app, _ = make_app(ollama_ok)
    async with client_for(app) as client:
        assert (await client.post("/api/cancel")).json() == {"cancelled": False, "turns": 0}


async def test_client_disconnect_cancels_generation_and_frees_the_conversation():
    """Drives the ASGI app by hand so the test can hang up in the middle of an answer."""
    import asyncio

    from tests.helpers import FakeLLM

    events = RecordingEvents()
    orchestrator = Orchestrator(FakeLLM("a", "HANG"), ContextManager(), events)
    app = create_app(Settings(_env_file=None))
    app.state.services = SimpleNamespace(orchestrator=orchestrator, events=events)

    body = json.dumps({"text": "hi", "conversation_id": "c"}).encode()
    hang_up, request_sent, sent = asyncio.Event(), False, []

    async def receive():
        nonlocal request_sent
        if not request_sent:
            request_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        await hang_up.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "path": "/api/chat",
        "raw_path": b"/api/chat",
        "query_string": b"",
        "root_path": "",
        "scheme": "http",
        "server": ("test", 80),
        "client": ("127.0.0.1", 1),
        "headers": [(b"host", b"test"), (b"content-type", b"application/json")],
    }
    handler = asyncio.create_task(app(scope, receive, send))
    await asyncio.wait_for(events.first_delta.wait(), 3)
    hang_up.set()
    await asyncio.wait_for(handler, 3)  # the handler must finish by itself

    conversation = orchestrator.contexts.items["c"]
    assert conversation.messages == [] and not conversation.lock.locked()
    assert orchestrator._active == {} and events.states()[-1] == "IDLE"


async def test_repetition_loop_is_a_clean_502_and_the_turn_is_rolled_back():
    body = ndjson(
        {"message": {"content": "ha"}, "done": False},
        {"error": "prediction aborted, token repeat limit reached"},
    )
    app, events = make_app(lambda r: httpx.Response(200, content=body))
    async with client_for(app) as client:
        response = await client.post("/api/chat", json={"text": "Szia", "conversation_id": "loop"})
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "llm_repetition"
    assert app.state.services.orchestrator.contexts.items["loop"].messages == []
    assert events.states() == ["THINKING", "ERROR", "IDLE"]
