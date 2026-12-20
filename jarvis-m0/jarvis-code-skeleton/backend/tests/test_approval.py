import pytest

from app.models.tools import ToolCall
from app.security.approval_broker import ApprovalBroker


@pytest.mark.asyncio
async def test_approval_fails_closed_until_ui_exists():
    broker = ApprovalBroker()
    assert await broker.request(ToolCall(name="danger", arguments={}), "session") is False
