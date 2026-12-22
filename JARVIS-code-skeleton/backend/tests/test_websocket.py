from types import SimpleNamespace

import pytest
from fastapi import WebSocketDisconnect

from app.api.event_bus import EventBus
from app.api.websocket import websocket_endpoint
from app.models.events import AssistantState


class FakeSocket:
    def __init__(self, services):
        self.app = SimpleNamespace(state=SimpleNamespace(services=services))
        self.sent, self.accepted = [], False

    async def accept(self):
        self.accepted = True

    async def send_json(self, data):
        self.sent.append(data)

    async def receive_text(self):
        raise WebSocketDisconnect()


@pytest.mark.parametrize("state", [AssistantState.IDLE, AssistantState.THINKING])
async def test_new_client_gets_the_current_state_first(state):
    services = SimpleNamespace(events=EventBus(), orchestrator=SimpleNamespace(state=state))
    socket = FakeSocket(services)
    await websocket_endpoint(socket)
    assert socket.accepted
    assert socket.sent[0]["type"] == "state_changed"
    assert socket.sent[0]["payload"] == {"state": state.value}
    assert services.events.clients == set()  # removed again after disconnect
