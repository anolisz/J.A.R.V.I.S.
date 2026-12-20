from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


class AssistantState(StrEnum):
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    TRANSCRIBING = "TRANSCRIBING"
    THINKING = "THINKING"
    WAITING_APPROVAL = "WAITING_APPROVAL"
    EXECUTING = "EXECUTING"
    SPEAKING = "SPEAKING"
    ERROR = "ERROR"


class EventType(StrEnum):
    STATE_CHANGED = "state_changed"
    TRANSCRIPT = "transcript"
    ASSISTANT_DELTA = "assistant_delta"
    ASSISTANT_MESSAGE = "assistant_message"
    APPROVAL_REQUIRED = "approval_required"
    TOOL_RESULT = "tool_result"
    ERROR = "error"


class BackendEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    type: EventType
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict[str, Any] = Field(default_factory=dict)


class ChatRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    # Client-chosen ids are restricted so they cannot be used to bloat memory or logs.
    conversation_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")


class ChatResponse(BaseModel):
    conversation_id: str
    message: str
    cancelled: bool = False
