from fastapi import WebSocket, WebSocketDisconnect

from app.models.events import BackendEvent, EventType


async def websocket_endpoint(websocket: WebSocket):
    # TODO(JARVIS, M3): validate Origin and authenticate before privileged use.
    await websocket.accept()
    services = websocket.app.state.services
    await services.events.connect(websocket)
    try:
        # A client that just (re)connected missed earlier events; tell it where things stand.
        snapshot = BackendEvent(
            type=EventType.STATE_CHANGED, payload={"state": services.orchestrator.state.value}
        )
        await websocket.send_json(snapshot.model_dump(mode="json"))
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await services.events.disconnect(websocket)
