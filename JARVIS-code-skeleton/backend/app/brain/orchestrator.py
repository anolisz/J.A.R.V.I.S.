import asyncio
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from app.brain.context_manager import ContextManager, Conversation
from app.brain.errors import (
    ChatError,
    ConversationBusyError,
    LLMResponseError,
    MessageTooLongError,
)
from app.brain.llm_client import ChatStats, LLMBackend, Message
from app.brain.prompts import build_system_prompt
from app.brain.reasoning import strip_reasoning
from app.models.events import (
    AssistantState,
    BackendEvent,
    ChatRequest,
    ChatResponse,
    EventType,
)

logger = logging.getLogger("jarvis.brain")


@dataclass
class _Turn:
    parts: list[str] = field(default_factory=list)
    stats: ChatStats | None = None
    cancelled: bool = False
    task: "asyncio.Task[None] | None" = None


class Orchestrator:
    """Owns one conversation turn: context, model call, events and rollback on failure."""

    def __init__(
        self,
        llm: LLMBackend,
        contexts: ContextManager,
        events,
        *,
        clock: Callable[[], date] = date.today,
    ):
        self.llm, self.contexts, self.events, self.clock = llm, contexts, events, clock
        self._active: dict[str, _Turn] = {}
        self.state = AssistantState.IDLE

    async def set_state(self, state: AssistantState) -> None:
        self.state = state
        await self.events.publish(
            BackendEvent(type=EventType.STATE_CHANGED, payload={"state": state.value})
        )

    async def chat(self, request: ChatRequest) -> ChatResponse:
        # Rejections below happen before any state change, so they never disturb a running turn.
        if len(request.text) > self.contexts.max_chars:
            raise MessageTooLongError(
                f"Message is too long: {len(request.text)} characters, "
                f"the limit is {self.contexts.max_chars}."
            )
        conversation = self.contexts.get_or_create(request.conversation_id)
        if conversation.lock.locked():
            raise ConversationBusyError(
                "This conversation is still answering the previous message."
            )
        async with conversation.lock:
            return await self._run_turn(conversation, request.text)

    async def _run_turn(self, conversation: Conversation, text: str) -> ChatResponse:
        cid = conversation.conversation_id
        turn = _Turn()
        completed = False
        self.contexts.append(conversation, "user", text)
        await self.set_state(AssistantState.THINKING)
        try:
            prompt: list[Message] = [
                {"role": "system", "content": build_system_prompt(self.clock())},
                *self.contexts.window(conversation),
            ]
            turn.task = asyncio.create_task(self._generate(cid, prompt, turn))
            self._active[cid] = turn
            try:
                await turn.task
            except asyncio.CancelledError:
                if not turn.cancelled:
                    raise  # the caller itself was cancelled (e.g. HTTP client disconnected)
                return ChatResponse(
                    conversation_id=cid, message="".join(turn.parts), cancelled=True
                )
            answer, leaked = strip_reasoning("".join(turn.parts))
            if leaked:
                logger.warning(
                    "model wrote its reasoning into the answer; it was removed from the reply and "
                    "history. Use a non-thinking model or set JARVIS_OLLAMA_THINK=default."
                )
            answer = answer.strip()
            if not answer:
                raise LLMResponseError("The model returned an empty answer.")
            self.contexts.append(conversation, "assistant", answer)
            completed = True
            await self.events.publish(
                BackendEvent(
                    type=EventType.ASSISTANT_MESSAGE,
                    payload={"conversation_id": cid, "text": answer},
                )
            )
            self._log_turn(cid, text, answer, turn.stats)
            return ChatResponse(conversation_id=cid, message=answer)
        except ChatError as exc:
            await self.events.publish(
                BackendEvent(
                    type=EventType.ERROR,
                    payload={"conversation_id": cid, "code": exc.code, "message": exc.message},
                )
            )
            await self.set_state(AssistantState.ERROR)
            raise
        finally:
            self._active.pop(cid, None)
            if not completed:  # keep history consistent: a failed or cancelled turn never happened
                self.contexts.rollback_last(conversation, "user")
            await self.set_state(AssistantState.IDLE)

    async def _generate(self, cid: str, prompt: list[Message], turn: _Turn) -> None:
        async for chunk in self.llm.chat_stream(prompt):
            if chunk.text:
                turn.parts.append(chunk.text)
                await self.events.publish(
                    BackendEvent(
                        type=EventType.ASSISTANT_DELTA,
                        payload={"conversation_id": cid, "text": chunk.text},
                    )
                )
            if chunk.stats is not None:
                turn.stats = chunk.stats

    async def cancel_active_turn(self) -> int:
        """Stop every running answer. Returns how many turns were cancelled."""
        running = [t for t in self._active.values() if t.task is not None and not t.task.done()]
        for turn in running:
            turn.cancelled = True
            turn.task.cancel()
        return len(running)

    @staticmethod
    def _log_turn(cid: str, question: str, answer: str, stats: ChatStats | None) -> None:
        # Lengths and counters only: conversation content is never written to logs.
        logger.info(
            "turn conversation=%s chars_in=%d chars_out=%d prompt_tokens=%s completion_tokens=%s",
            cid,
            len(question),
            len(answer),
            stats.prompt_tokens if stats else None,
            stats.completion_tokens if stats else None,
        )
