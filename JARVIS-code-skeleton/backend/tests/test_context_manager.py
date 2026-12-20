from app.brain.context_manager import ContextManager


def test_same_id_returns_same_conversation():
    contexts = ContextManager()
    assert contexts.get_or_create("abc") is contexts.get_or_create("abc")


def test_missing_id_creates_distinct_conversations():
    contexts = ContextManager()
    assert (
        contexts.get_or_create(None).conversation_id != contexts.get_or_create(None).conversation_id
    )


def test_history_is_bounded_and_keeps_newest():
    contexts = ContextManager(max_messages=3)
    conversation = contexts.get_or_create("c")
    for i in range(10):
        contexts.append(conversation, "user", f"m{i}")
    assert [m["content"] for m in conversation.messages] == ["m7", "m8", "m9"]


import asyncio  # noqa: E402

import pytest  # noqa: E402


@pytest.mark.parametrize("bad", ["", "a b", "x" * 65, "../etc", "id;drop", "ö"])
def test_invalid_conversation_ids_are_rejected(bad):
    with pytest.raises(ValueError):
        ContextManager().get_or_create(bad)


def test_least_recently_used_conversation_is_evicted():
    contexts = ContextManager(max_conversations=2)
    contexts.get_or_create("a")
    contexts.get_or_create("b")
    contexts.get_or_create("a")  # refresh a, so b is now the oldest
    contexts.get_or_create("c")
    assert list(contexts.items) == ["a", "c"]


def test_busy_conversation_is_never_evicted():
    async def scenario():
        contexts = ContextManager(max_conversations=1)
        busy = contexts.get_or_create("busy")
        await busy.lock.acquire()
        contexts.get_or_create("other")
        return contexts

    assert "busy" in asyncio.run(scenario()).items


def test_window_respects_char_budget_and_starts_with_user():
    contexts = ContextManager(max_messages=20, max_chars=25)
    conv = contexts.get_or_create("c")
    for role, text in [
        ("user", "u1" * 5),
        ("assistant", "a1" * 5),
        ("user", "u2" * 5),
        ("assistant", "a2" * 5),
    ]:
        contexts.append(conv, role, text)
    window = contexts.window(conv)
    assert [m["content"] for m in window] == ["u2" * 5, "a2" * 5]


def test_window_always_keeps_the_newest_message():
    contexts = ContextManager(max_chars=5)
    conv = contexts.get_or_create("c")
    contexts.append(conv, "user", "x" * 50)
    assert contexts.window(conv) == [{"role": "user", "content": "x" * 50}]


def test_rollback_only_removes_matching_role():
    contexts = ContextManager()
    conv = contexts.get_or_create("c")
    contexts.append(conv, "user", "hi")
    contexts.rollback_last(conv, "assistant")
    assert len(conv.messages) == 1
    contexts.rollback_last(conv, "user")
    assert conv.messages == []


def test_reset_removes_idle_conversation():
    contexts = ContextManager()
    contexts.get_or_create("c")
    assert contexts.reset("c") is True and contexts.reset("c") is False
