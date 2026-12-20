from fastapi import APIRouter, Request

from app.models.events import ChatRequest, ChatResponse

router = APIRouter()


@router.get("/health")
async def health(request: Request):
    services = request.app.state.services
    return {"status": "ok", "llm": await services.llm.health_status()}


@router.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest, request: Request):
    return await request.app.state.services.orchestrator.chat(body)


@router.post("/cancel")
async def cancel(request: Request):
    await request.app.state.services.orchestrator.cancel_active_turn()
    return {"cancelled": True}
