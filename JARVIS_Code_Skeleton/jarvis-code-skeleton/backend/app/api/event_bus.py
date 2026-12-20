import asyncio

from fastapi import WebSocket

from app.models.events import BackendEvent


class EventBus:
    def __init__(self):
        self.clients: set[WebSocket] = set()
        self.lock = asyncio.Lock()

    async def connect(self, ws: WebSocket):
        async with self.lock:
            self.clients.add(ws)

    async def disconnect(self, ws: WebSocket):
        async with self.lock:
            self.clients.discard(ws)

    async def publish(self, event: BackendEvent):
        async with self.lock:
            clients = list(self.clients)
        for ws in clients:
            try:
                await ws.send_json(event.model_dump(mode="json"))
            except Exception:
                await self.disconnect(ws)
