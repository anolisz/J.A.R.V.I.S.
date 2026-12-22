import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.api.websocket import websocket_endpoint
from app.brain.errors import ChatError
from app.config import ENV_FILE, Settings, get_settings
from app.logging_setup import configure_logging
from app.services.container import ServiceContainer

logger = logging.getLogger("jarvis.app")


def describe_settings(settings: Settings) -> str:
    """One startup line that answers 'which model and which .env is this server really using?'"""
    env = f"{ENV_FILE} ({'found' if ENV_FILE.exists() else 'NOT FOUND, defaults used'})"
    return (
        f"model={settings.ollama_model} ollama={settings.ollama_base_url} "
        f"think={settings.ollama_think} num_ctx={settings.ollama_num_ctx} "
        f"database={settings.database_path} env_file={env}"
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    logger.info("starting: %s", describe_settings(settings))
    services = ServiceContainer(settings)
    await services.start()
    app.state.services = services
    yield
    await services.stop()


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_logging()
    settings = settings or get_settings()
    app = FastAPI(title="J.A.R.V.I.S.", lifespan=lifespan)
    # Origins come from configuration. CORS is a browser-side convenience, not authentication:
    # TODO(JARVIS, M3): Origin/Host checks and a session token before privileged tools.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "Authorization"],
    )

    @app.exception_handler(ChatError)
    async def chat_error_handler(request: Request, exc: ChatError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    app.include_router(router, prefix="/api")
    app.websocket("/ws")(websocket_endpoint)
    return app


app = create_app()
