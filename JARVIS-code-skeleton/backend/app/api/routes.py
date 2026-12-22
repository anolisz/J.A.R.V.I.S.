import asyncio
import contextlib
from collections.abc import Coroutine
from typing import Any

from fastapi import APIRouter, Request, Response

from app.models.events import ChatRequest, ChatResponse

router = APIRouter()

DISCONNECT_POLL_SECONDS = 0.25


async def run_unless_disconnected(coro: Coroutine[Any, Any, Any], request: Request) -> Any:
    """Await `coro`, but cancel it if the HTTP client goes away first.

    uvicorn keeps running a plain JSON handler after the client disconnects, which would leave
    the model generating for nobody (and the conversation locked). Returns None on disconnect.
    """
    task = asyncio.ensure_future(coro)
    try:
        while True:
            done, _ = await asyncio.wait({task}, timeout=DISCONNECT_POLL_SECONDS)
            if done:
                return task.result()
            if await request.is_disconnected():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
                return None
    except asyncio.CancelledError:
        task.cancel()
        raise


@router.get("/health")
async def health(request: Request):
    services = request.app.state.services
    llm = await services.llm.health()
    body = {
        "status": "ok",
        "llm": llm.status,
        "model": {"name": llm.model, "installed": llm.model_installed},
        "limits": {"max_message_chars": services.orchestrator.contexts.max_chars},
    }
    if llm.detail:
        body["detail"] = llm.detail
    return body


@router.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest, request: Request):
    orchestrator = request.app.state.services.orchestrator
    result = await run_unless_disconnected(orchestrator.chat(body), request)
    if result is None:
        return Response(status_code=499)  # client closed the request; nobody reads this
    return result


@router.post("/cancel")
async def cancel(request: Request):
    turns = await request.app.state.services.orchestrator.cancel_active_turn()
    return {"cancelled": turns > 0, "turns": turns}
