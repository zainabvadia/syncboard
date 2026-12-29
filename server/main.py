"""SyncBoard server: FastAPI + WebSockets."""
from __future__ import annotations

import json
import os
import re
import uuid

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

from merge import InvalidOp, validate_op
from room import PALETTE, Client, Hub, Store

MAX_MSG = 200_000
ROOM_RE = re.compile(r"^[a-zA-Z0-9_-]{1,40}$")


def create_app(db_path: str | None = None) -> FastAPI:
    app = FastAPI(title="SyncBoard")
    hub = Hub(Store(db_path or os.environ.get("SYNCBOARD_DB", "syncboard.db")))
    app.state.hub = hub

    @app.get("/health")
    def health():
        return {"ok": True, "rooms": len(hub.rooms)}

    @app.websocket("/ws/{room_name}")
    async def ws(websocket: WebSocket, room_name: str, name: str = "Guest"):
        if not ROOM_RE.match(room_name):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        room = hub.room(room_name)
        cid = uuid.uuid4().hex[:12]
        client = Client(cid, (name or "Guest")[:24], PALETTE[len(room.clients) % len(PALETTE)], websocket)
        room.add(client)
        await websocket.send_text(json.dumps({
            "t": "snapshot", "you": cid, "color": client.color,
            "clock": room.max_clock, "state": room.state,
            "peers": [{"id": c.id, "name": c.name, "color": c.color} for c in room.clients.values() if c.id != cid],
        }))
        await room.broadcast({"t": "join", "id": cid, "name": client.name, "color": client.color}, exclude=cid)
        try:
            while True:
                raw = await websocket.receive_text()
                if len(raw) > MAX_MSG:
                    await websocket.send_text(json.dumps({"t": "error", "msg": "message too large"}))
                    continue
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                kind = msg.get("t") if isinstance(msg, dict) else None
                if kind == "op":
                    if not client.op_bucket.allow():
                        await websocket.send_text(json.dumps({"t": "error", "msg": "rate limited"}))
                        continue
                    try:
                        op = validate_op(msg.get("op"))
                    except InvalidOp as e:
                        await websocket.send_text(json.dumps({"t": "error", "msg": str(e)}))
                        continue
                    if room.apply(op):
                        await room.broadcast({"t": "op", "op": op}, exclude=cid)
                        room.ops_since_flush += 1
                        if room.ops_since_flush >= 20:
                            room.flush()
                elif kind == "cursor":
                    if not client.cursor_bucket.allow():
                        continue
                    x, y = msg.get("x"), msg.get("y")
                    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                        await room.broadcast({"t": "cursor", "id": cid, "x": x, "y": y}, exclude=cid)
        except WebSocketDisconnect:
            pass
        finally:
            room.remove(cid)
            room.flush()
            await room.broadcast({"t": "leave", "id": cid})

    dist = os.environ.get("SYNCBOARD_STATIC", os.path.join(os.path.dirname(__file__), "..", "web", "dist"))
    if os.path.isdir(dist):
        from fastapi.staticfiles import StaticFiles
        app.mount("/", StaticFiles(directory=dist, html=True), name="web")

    return app


app = create_app()
