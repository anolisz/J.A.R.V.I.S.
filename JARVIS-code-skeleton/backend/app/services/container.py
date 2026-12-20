from app.api.event_bus import EventBus
from app.brain.context_manager import ContextManager
from app.brain.llm_client import OllamaClient
from app.brain.orchestrator import Orchestrator
from app.memory.database import Database
from app.security.approval_broker import ApprovalBroker
from app.security.audit import AuditLogger
from app.security.policy_engine import PolicyEngine
from app.tools.application_tools import register_application_tools
from app.tools.executor import ToolExecutor
from app.tools.file_tools import register_file_tools
from app.tools.registry import ToolRegistry
from app.tools.system_tools import register_system_tools


class ServiceContainer:
    def __init__(self, settings):
        self.settings = settings
        self.events = EventBus()
        self.llm = OllamaClient(
            settings.ollama_base_url,
            settings.ollama_model,
            think=settings.think_value(),
            num_ctx=settings.ollama_num_ctx,
            keep_alive=settings.ollama_keep_alive,
            timeout_seconds=settings.ollama_timeout_seconds,
        )
        self.contexts = ContextManager(settings.context_max_messages, settings.context_max_chars)
        self.database = Database(settings.database_path)
        self.approvals = ApprovalBroker(settings.approval_timeout_seconds)
        self.audit = AuditLogger()
        self.policies = PolicyEngine()
        self.registry = ToolRegistry()
        register_system_tools(self.registry)
        register_application_tools(self.registry)
        register_file_tools(self.registry)
        self.executor = ToolExecutor(self.registry, self.policies, self.approvals, self.audit)
        self.orchestrator = Orchestrator(self.llm, self.contexts, self.events)

    async def start(self):
        self.database.open()

    async def stop(self):
        self.database.close()
        await self.llm.close()
