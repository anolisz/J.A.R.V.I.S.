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
