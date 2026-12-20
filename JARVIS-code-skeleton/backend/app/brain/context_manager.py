import asyncio
import re
from collections import OrderedDict
from dataclasses import dataclass, field
from uuid import uuid4

CONVERSATION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


@dataclass
class Conversation:
    conversation_id: str
    messages: list[dict[str, str]] = field(default_factory=list)
    # Held for the whole duration of a turn: one reply at a time per conversation.
    lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)


class ContextManager:
    """In-memory conversations with bounded history (persistence arrives in M6).

    Three bounds protect memory and the model's context window:
    - at most `max_conversations` conversations (least recently used are dropped),
    - at most `max_messages` stored per conversation,
    - at most `max_chars` of history sent to the model (a rough proxy for tokens).
    """

    def __init__(self, max_messages: int = 20, max_chars: int = 6000, max_conversations: int = 100):
        self.max_messages = max_messages
        self.max_chars = max_chars
        self.max_conversations = max_conversations
        self.items: OrderedDict[str, Conversation] = OrderedDict()

    def get_or_create(self, conversation_id: str | None) -> Conversation:
        if conversation_id is None:
            key = str(uuid4())
        elif CONVERSATION_ID_RE.match(conversation_id):
            key = conversation_id
        else:
            raise ValueError("conversation_id must be 1-64 characters: letters, digits, - or _")
        conversation = self.items.get(key)
        if conversation is None:
            conversation = self.items[key] = Conversation(key)
            self._evict(keep=key)
        self.items.move_to_end(key)
        return conversation

    def _evict(self, keep: str) -> None:
        """Drop least-recently-used idle conversations, never `keep` (the one just created)."""
        while len(self.items) > self.max_conversations:
            for key, conversation in self.items.items():
                if key != keep and not conversation.lock.locked():
                    del self.items[key]
                    break
            else:
                return  # everything else is mid-turn; stay over the limit until they finish

    def reset(self, conversation_id: str) -> bool:
        conversation = self.items.get(conversation_id)
        if conversation is None or conversation.lock.locked():
            return False
        del self.items[conversation_id]
        return True

    def append(self, conversation: Conversation, role: str, content: str) -> None:
        conversation.messages.append({"role": role, "content": content})
        conversation.messages = conversation.messages[-self.max_messages :]

    def rollback_last(self, conversation: Conversation, role: str) -> None:
        """Remove the newest message if it has `role` (undo a turn that did not complete)."""
        if conversation.messages and conversation.messages[-1]["role"] == role:
            conversation.messages.pop()

    def window(self, conversation: Conversation) -> list[dict[str, str]]:
        """Newest messages that fit `max_chars`, always starting with a user message."""
        selected: list[dict[str, str]] = []
        total = 0
        for message in reversed(conversation.messages):
            size = len(message["content"])
            if selected and total + size > self.max_chars:
                break
            selected.append(message)
            total += size
        selected.reverse()
        while selected and selected[0]["role"] != "user":
            selected.pop(0)
        return selected
