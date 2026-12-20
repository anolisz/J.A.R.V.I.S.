from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.api.routes import router
from app.api.websocket import websocket_endpoint
from app.services.container import ServiceContainer

@asynccontextmanager
async def lifespan(app: FastAPI):
    services = ServiceContainer(get_settings())
    await services.start()
    app.state.services = services
    yield
    await services.stop()

def create_app() -> FastAPI:
    app = FastAPI(title="J.A.R.V.I.S.", lifespan=lifespan)
    # Development origins only. Tighten and authenticate before privileged tools.
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:1420", "tauri://localhost"],
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type", "Authorization"])
    app.include_router(router, prefix="/api")
    app.websocket("/ws")(websocket_endpoint)
    return app

app = create_app()
