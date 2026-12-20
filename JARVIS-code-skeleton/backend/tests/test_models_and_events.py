import asyncio

import pytest
from pydantic import ValidationError

from app.api.event_bus import EventBus
from app.models.events import BackendEvent, ChatRequest, EventType


@pytest.mark.parametrize("text", ["", "x" * 20001])
def test_chat_request_rejects_bad_length(text):
    with pytest.raises(ValidationError):
        ChatRequest(text=text)


def test_chat_request_accepts_boundaries():
    assert ChatRequest(text="x").conversation_id is None
    assert len(ChatRequest(text="x" * 20000).text) == 20000


def test_event_has_unique_id_and_utc_timestamp():
    a, b = (BackendEvent(type=EventType.ERROR) for _ in range(2))
    assert a.event_id != b.event_id
    assert a.timestamp.utcoffset().total_seconds() == 0


class _FakeSocket:
    def __init__(self, fail=False):
        self.fail, self.sent = fail, []

    async def send_json(self, data):
        if self.fail:
            raise RuntimeError("closed")
        self.sent.append(data)


def test_event_bus_delivers_and_drops_dead_clients():
    async def scenario():
        bus = EventBus()
        good, dead = _FakeSocket(), _FakeSocket(fail=True)
        await bus.connect(good)
        await bus.connect(dead)
        await bus.publish(BackendEvent(type=EventType.STATE_CHANGED, payload={"state": "IDLE"}))
        return bus, good

    bus, good = asyncio.run(scenario())
    assert good.sent[0]["type"] == "state_changed"
    assert len(bus.clients) == 1
