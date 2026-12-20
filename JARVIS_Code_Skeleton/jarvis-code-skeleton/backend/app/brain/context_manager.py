from dataclasses import dataclass, field
from uuid import uuid4


@dataclass
class Conversation:
    conversation_id: str
    messages: list[dict[str, str]] = field(default_factory=list)


class ContextManager:
    def __init__(self, max_messages: int = 20):
        self.max_messages = max_messages
        self.items: dict[str, Conversation] = {}

    def get_or_create(self, conversation_id: str | None) -> Conversation:
        key = conversation_id or str(uuid4())
        return self.items.setdefault(key, Conversation(key))

    def append(self, conversation: Conversation, role: str, content: str):
        conversation.messages.append({"role": role, "content": content})
        conversation.messages = conversation.messages[-self.max_messages :]
