from app.models.events import AssistantState, BackendEvent, ChatRequest, ChatResponse, EventType


class Orchestrator:
    def __init__(self, llm, contexts, events):
        self.llm, self.contexts, self.events = llm, contexts, events

    async def set_state(self, state: AssistantState):
        await self.events.publish(
            BackendEvent(type=EventType.STATE_CHANGED, payload={"state": state.value})
        )

    async def chat(self, request: ChatRequest) -> ChatResponse:
        conversation = self.contexts.get_or_create(request.conversation_id)
        self.contexts.append(conversation, "user", request.text)
        await self.set_state(AssistantState.THINKING)
        try:
            answer = await self.llm.chat(conversation.messages)
            self.contexts.append(conversation, "assistant", answer)
            await self.events.publish(
                BackendEvent(
                    type=EventType.ASSISTANT_MESSAGE,
                    payload={"conversation_id": conversation.conversation_id, "text": answer},
                )
            )
            return ChatResponse(conversation_id=conversation.conversation_id, message=answer)
        finally:
            await self.set_state(AssistantState.IDLE)

    async def cancel_active_turn(self):
        # TODO(JARVIS): own/cancel active tasks with cancellation tokens.
        return None
