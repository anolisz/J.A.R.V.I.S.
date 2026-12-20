"""ToolExecutor behaviour.

Passing tests pin behaviour that is already correct. The `xfail(strict=True)` tests document
known fail-open gaps found in the M0 review; they must flip to passing in M3 (security core),
at which point pytest reports XPASS(strict) and forces removal of the marker.
"""

import pytest
from pydantic import BaseModel

from app.models.tools import PermissionLevel, ToolCall
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolDefinition, ToolRegistry


class NoArgs(BaseModel):
    pass


class FakePolicy:
    def __init__(self, decision):
        self.decision = decision

    def evaluate(self, tool):
        return self.decision


class FakeApprovals:
    def __init__(self, answer=False):
        self.answer, self.calls = answer, 0

    async def request(self, call, session_id):
        self.calls += 1
        return self.answer


class FakeAudit:
    def __init__(self, fail=False):
        self.fail, self.events = fail, []

    async def record(self, event, metadata):
        if self.fail:
            raise RuntimeError("audit store unavailable")
        self.events.append(event)


def make(decision=PermissionLevel.AUTO, approvals=None, audit=None):
    ran: list[int] = []

    async def tool_fn():
        ran.append(1)
        return {"ok": True}

    registry = ToolRegistry()
    registry.register(ToolDefinition("t", "test tool", NoArgs, PermissionLevel.AUTO, tool_fn))
    audit = audit or FakeAudit()
    approvals = approvals or FakeApprovals()
    executor = ToolExecutor(registry, FakePolicy(decision), approvals, audit)
    return executor, ran, audit, approvals


async def test_auto_tool_executes_and_is_audited():
    executor, ran, audit, _ = make()
    result = await executor.execute(ToolCall(name="t"), "s")
    assert (result.status, result.result, ran) == ("success", {"ok": True}, [1])
    assert audit.events == ["tool_executed"]


async def test_unknown_tool_is_denied():
    executor, ran, audit, _ = make()
    result = await executor.execute(ToolCall(name="run_command", arguments={"cmd": "dir"}), "s")
    assert result.status == "denied" and ran == []
    assert audit.events == ["tool_denied"]


async def test_deny_decision_blocks_execution():
    executor, ran, _, _ = make(decision=PermissionLevel.DENY)
    assert (await executor.execute(ToolCall(name="t"), "s")).status == "denied"
    assert ran == []


async def test_confirm_without_approval_blocks_execution():
    executor, ran, _, approvals = make(decision=PermissionLevel.CONFIRM)
    assert (await executor.execute(ToolCall(name="t"), "s")).status == "denied"
    assert (approvals.calls, ran) == (1, [])


async def test_confirm_with_approval_executes():
    executor, ran, _, _ = make(decision=PermissionLevel.CONFIRM, approvals=FakeApprovals(True))
    assert (await executor.execute(ToolCall(name="t"), "s")).status == "success"
    assert ran == [1]


def test_tool_call_envelope_rejects_unknown_fields():
    with pytest.raises(ValueError):
        ToolCall(name="t", arguments={}, permission="auto")


@pytest.mark.xfail(strict=True, reason="M3: executor must treat unknown policy values as DENY")
@pytest.mark.parametrize("decision", ["allow", None, "AUTO "])
async def test_unknown_policy_decision_must_fail_closed(decision):
    executor, ran, _, _ = make(decision=decision)
    result = await executor.execute(ToolCall(name="t"), "s")
    assert result.status == "denied" and ran == []


@pytest.mark.xfail(strict=True, reason="M3: tool argument models must forbid extra fields")
async def test_extra_arguments_must_be_rejected():
    executor, ran, _, _ = make()
    result = await executor.execute(ToolCall(name="t", arguments={"executable_path": "x.exe"}), "s")
    assert result.status == "invalid" and ran == []


@pytest.mark.xfail(strict=True, reason="M3: audit must be written before execution; fail closed")
async def test_audit_outage_must_prevent_execution():
    executor, ran, _, _ = make(audit=FakeAudit(fail=True))
    try:
        result = await executor.execute(ToolCall(name="t"), "s")
        assert result.status == "denied"
    finally:
        assert ran == []
