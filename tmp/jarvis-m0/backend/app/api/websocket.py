from fastapi import WebSocket, WebSocketDisconnect


async def websocket_endpoint(websocket: WebSocket):
    # TODO(JARVIS): validate Origin and authenticate before privileged use.
    await websocket.accept()
    bus = websocket.app.state.services.events
    await bus.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        await bus.disconnect(websocket)
