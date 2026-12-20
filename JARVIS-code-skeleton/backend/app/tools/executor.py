from app.models.tools import PermissionLevel, ToolCall, ToolResult


class ToolExecutor:
    def __init__(self, registry, policies, approvals, audit):
        self.registry, self.policies = registry, policies
        self.approvals, self.audit = approvals, audit

    async def execute(self, call: ToolCall, session_id: str) -> ToolResult:
        tool = self.registry.get(call.name)
        if tool is None:
            await self.audit.record("tool_denied", {"tool": call.name, "reason": "unknown"})
            return ToolResult(tool_name=call.name, status="denied", error="Unknown tool")
        try:
            args = tool.args_model.model_validate(call.arguments)
        except Exception:
            await self.audit.record("tool_denied", {"tool": call.name, "reason": "invalid_args"})
            return ToolResult(tool_name=call.name, status="invalid", error="Invalid arguments")
        decision = self.policies.evaluate(tool)
        if decision == PermissionLevel.DENY:
            return ToolResult(tool_name=call.name, status="denied")
        if decision == PermissionLevel.CONFIRM:
            if not await self.approvals.request(call, session_id):
                return ToolResult(tool_name=call.name, status="denied")
        try:
            result = await tool.function(**args.model_dump())
            await self.audit.record("tool_executed", {"tool": call.name})
            return ToolResult(tool_name=call.name, status="success", result=result)
        except Exception:
            await self.audit.record("tool_failed", {"tool": call.name})
            return ToolResult(tool_name=call.name, status="error", error="Execution failed")
