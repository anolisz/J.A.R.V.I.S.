import asyncio
from datetime import date

import pytest

from app.brain.context_manager import ContextManager
from app.brain.errors import (
    ConversationBusyError,
    LLMResponseError,
    LLMUnavailableError,
    MessageTooLongError,
)
from app.brain.orchestrator import Orchestrator
from app.models.events import ChatRequest
from tests.helpers import FakeLLM, RecordingEvents

TODAY = date(2026, 12, 20)


def make(*script, **ctx):
    llm, events = FakeLLM(*script), RecordingEvents()
    contexts = ContextManager(**ctx)
    return Orchestrator(llm, contexts, events, clock=lambda: TODAY), llm, contexts, events


async def test_successful_turn_streams_and_stores_history():
    orch, llm, contexts, events = make("Szia", " Világ", "!")
    response = await orch.chat(ChatRequest(text="Helló", conversation_id="c1"))
    assert (response.message, response.cancelled) == ("Szia Világ!", False)
    assert events.states() == ["THINKING", "IDLE"]
    assert events.types() == ["state_changed"] + ["assistant_delta"] * 3 + [
        "assistant_message",
        "state_changed",
    ]
    assert contexts.items["c1"].messages == [
        {"role": "user", "content": "Helló"},
        {"role": "assistant", "content": "Szia Világ!"},
    ]


async def test_system_prompt_is_sent_but_never_stored():
    orch, llm, contexts, _ = make("ok")
    await orch.chat(ChatRequest(text="Helló", conversation_id="c1"))
    system, user = llm.calls[0]
    assert system["role"] == "system" and "Hungarian" in system["content"]
    assert "2026-12-20 (Sunday)" in system["content"]
    assert "no tools" in system["content"]
    assert user == {"role": "user", "content": "Helló"}
    assert all(m["role"] != "system" for m in contexts.items["c1"].messages)


async def test_second_turn_sees_the_first():
    orch, llm, _, _ = make("egy")
    first = await orch.chat(ChatRequest(text="első"))
    await orch.chat(ChatRequest(text="második", conversation_id=first.conversation_id))
    roles = [m["role"] for m in llm.calls[1]]
    assert roles == ["system", "user", "assistant", "user"]


async def test_history_sent_to_model_is_bounded():
    orch, llm, _, _ = make("x" * 40, max_chars=100)
    for i in range(6):
        await orch.chat(ChatRequest(text=f"kérdés {i}", conversation_id="c"))
    history = llm.calls[-1][1:]
    assert sum(len(m["content"]) for m in history) <= 100 + len("kérdés 5")
    assert history[-1]["content"] == "kérdés 5" and history[0]["role"] == "user"


async def test_llm_failure_rolls_back_and_reports():
    orch, _, contexts, events = make(LLMUnavailableError("down"))
    with pytest.raises(LLMUnavailableError):
        await orch.chat(ChatRequest(text="Helló", conversation_id="c"))
    assert contexts.items["c"].messages == []
    assert events.states() == ["THINKING", "ERROR", "IDLE"]
    error = next(e for e in events.events if e.type.value == "error")
    assert error.payload["code"] == "llm_unavailable"


async def test_failure_midway_discards_partial_answer():
    orch, _, contexts, _ = make("Szia", LLMResponseError("boom"))
    with pytest.raises(LLMResponseError):
        await orch.chat(ChatRequest(text="Helló", conversation_id="c"))
    assert contexts.items["c"].messages == []


async def test_empty_answer_is_an_error():
    orch, _, contexts, _ = make("   ")
    with pytest.raises(LLMResponseError, match="empty"):
        await orch.chat(ChatRequest(text="Helló", conversation_id="c"))
    assert contexts.items["c"].messages == []


async def test_message_longer_than_context_is_rejected_without_side_effects():
    orch, llm, contexts, events = make("ok", max_chars=500)
    with pytest.raises(MessageTooLongError):
        await orch.chat(ChatRequest(text="x" * 501, conversation_id="c"))
    assert llm.calls == [] and events.events == [] and "c" not in contexts.items


async def test_busy_conversation_is_rejected_and_does_not_disturb_the_running_turn():
    orch, llm, _, events = make("a", "HANG")
    first = asyncio.create_task(orch.chat(ChatRequest(text="egy", conversation_id="c")))
    await events.first_delta.wait()
    states_before = list(events.states())
    with pytest.raises(ConversationBusyError):
        await orch.chat(ChatRequest(text="kettő", conversation_id="c"))
    assert events.states() == states_before  # no spurious IDLE while the first turn runs
    await orch.cancel_active_turn()
    await first


async def test_different_conversations_do_not_block_each_other():
    orch, _, _, events = make("a", "HANG")
    slow = asyncio.create_task(orch.chat(ChatRequest(text="egy", conversation_id="slow")))
    await events.first_delta.wait()
    other = Orchestrator(FakeLLM("gyors"), orch.contexts, events, clock=lambda: TODAY)
    assert (await other.chat(ChatRequest(text="kettő", conversation_id="fast"))).message == "gyors"
    await orch.cancel_active_turn()
    await slow


async def test_cancel_stops_generation_and_rolls_back():
    orch, _, contexts, events = make("Szia", "HANG")
    task = asyncio.create_task(orch.chat(ChatRequest(text="Helló", conversation_id="c")))
    await events.first_delta.wait()
    assert await orch.cancel_active_turn() == 1
    response = await task
    assert (response.cancelled, response.message) == (True, "Szia")
    assert contexts.items["c"].messages == []
    assert events.states()[-1] == "IDLE"
    assert await orch.cancel_active_turn() == 0


async def test_cancel_works_before_the_first_token():
    orch, _, contexts, _ = make("HANG")
    task = asyncio.create_task(orch.chat(ChatRequest(text="Helló", conversation_id="c")))
    for _ in range(5):
        await asyncio.sleep(0)
    assert await orch.cancel_active_turn() == 1
    assert (await task).cancelled is True
    assert contexts.items["c"].messages == []


async def test_caller_cancellation_propagates_and_cleans_up():
    orch, _, contexts, events = make("a", "HANG")
    task = asyncio.create_task(orch.chat(ChatRequest(text="Helló", conversation_id="c")))
    await events.first_delta.wait()
    task.cancel()  # e.g. the HTTP client disconnected
    with pytest.raises(asyncio.CancelledError):
        await task
    assert contexts.items["c"].messages == []
    assert events.states()[-1] == "IDLE" and not contexts.items["c"].lock.locked()
    assert orch._active == {}


async def test_conversation_is_usable_after_a_failed_turn():
    orch, _, _, _ = make(LLMUnavailableError("down"))
    with pytest.raises(LLMUnavailableError):
        await orch.chat(ChatRequest(text="egy", conversation_id="c"))
    orch.llm.script = ["rendben"]
    assert (await orch.chat(ChatRequest(text="kettő", conversation_id="c"))).message == "rendben"


async def test_reasoning_that_leaks_into_the_answer_is_removed_from_reply_and_history():
    orch, llm, contexts, _ = make("<think>a felhasználó köszön</think>", "\n\nSzia", "!")
    response = await orch.chat(ChatRequest(text="Helló", conversation_id="c"))
    assert response.message == "Szia!"
    assert contexts.items["c"].messages[-1] == {"role": "assistant", "content": "Szia!"}
    await orch.chat(ChatRequest(text="még", conversation_id="c"))
    assert all("think" not in m["content"] for m in llm.calls[1])


async def test_answer_that_is_only_reasoning_counts_as_empty():
    orch, _, contexts, _ = make("<think>csak gondolkodás</think>")
    with pytest.raises(LLMResponseError, match="empty"):
        await orch.chat(ChatRequest(text="Helló", conversation_id="c"))
    assert contexts.items["c"].messages == []


async def test_orchestrator_tracks_its_current_state():
    orch, _, _, events = make("ok")
    assert orch.state.value == "IDLE"
    await orch.chat(ChatRequest(text="Helló", conversation_id="c"))
    assert orch.state.value == "IDLE" and events.states() == ["THINKING", "IDLE"]
    failing, _, _, _ = make(LLMUnavailableError("down"))
    with pytest.raises(LLMUnavailableError):
        await failing.chat(ChatRequest(text="Helló", conversation_id="c"))
    assert failing.state.value == "IDLE"
