import pytest
from pydantic import BaseModel

from app.models.tools import PermissionLevel
from app.tools.registry import ToolDefinition, ToolRegistry


class Args(BaseModel):
    value: int


async def sample(value: int):
    return {"value": value}


def test_register_and_lookup():
    registry = ToolRegistry()
    tool = ToolDefinition("sample", "test", Args, PermissionLevel.AUTO, sample)
    registry.register(tool)
    assert registry.get("sample") is tool


def test_duplicate_registration_rejected():
    registry = ToolRegistry()
    tool = ToolDefinition("sample", "test", Args, PermissionLevel.AUTO, sample)
    registry.register(tool)
    with pytest.raises(ValueError):
        registry.register(tool)
