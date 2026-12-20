from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class PermissionLevel(StrEnum):
    AUTO = "auto"
    CONFIRM = "confirm"
    DENY = "deny"


class ToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolResult(BaseModel):
    tool_name: str
    status: str
    result: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
