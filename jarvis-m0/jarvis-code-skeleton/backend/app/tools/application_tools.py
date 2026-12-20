from pydantic import BaseModel, Field

from app.models.tools import PermissionLevel
from app.tools.registry import ToolDefinition


class OpenApplicationArgs(BaseModel):
    app_id: str = Field(min_length=1, max_length=40)


async def open_application(app_id: str):
    # TODO(JARVIS): map app_id to fixed allowlist; never accept arbitrary executable paths.
    raise NotImplementedError


def register_application_tools(registry):
    registry.register(
        ToolDefinition(
            "open_application",
            "Open an allowlisted application.",
            OpenApplicationArgs,
            PermissionLevel.CONFIRM,
            open_application,
        )
    )
