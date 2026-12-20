from pydantic import BaseModel

from app.models.tools import PermissionLevel
from app.tools.registry import ToolDefinition


class EmptyArgs(BaseModel):
    pass


async def get_system_status():
    # TODO(JARVIS): implement limited psutil metrics.
    return {"status": "not_implemented"}


def register_system_tools(registry):
    registry.register(
        ToolDefinition(
            "get_system_status",
            "Return limited system metrics.",
            EmptyArgs,
            PermissionLevel.AUTO,
            get_system_status,
        )
    )
