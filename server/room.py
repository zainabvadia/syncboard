"""Rooms, persistence and per-client rate limiting."""
from __future__ import annotations

import json
import sqlite3
import time
import threading
from dataclasses import dataclass, field

from fastapi import WebSocket

from merge import State, apply_op

PALETTE = ["#ef4444", "#f59e0b", "#10b981", "#3b82f6", "#8b5cf6", "#ec4899", "#14b8a6", "#f97316"]


class TokenBucket:
    def __init__(self, rate: float, burst: int, now=time.monotonic):
        self.rate, self.burst, self.now = rate, burst, now
        self.tokens = float(burst)
        self.t = now()

    def allow(self) -> bool:
        t = self.now()
        self.tokens = min(self.burst, self.tokens + (t - self.t) * self.rate)
        self.t = t
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False


class Store:
    """Tiny SQLite persistence: one JSON blob per room."""

    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        self.db.execute("create table if not exists rooms (name text primary key, state text not null)")
        self.db.commit()

    def load(self, name: str) -> State:
        with self.lock:
            row = self.db.execute("select state from rooms where name=?", (name,)).fetchone()
        return json.loads(row[0]) if row else {}

    def save(self, name: str, state: State) -> None:
        with self.lock:
            self.db.execute(
                "insert into rooms(name,state) values(?,?) on conflict(name) do update set state=excluded.state",
                (name, json.dumps(state)),
            )
            self.db.commit()


@dataclass
class Client:
    id: str
    name: str
    color: str
    ws: WebSocket
    op_bucket: TokenBucket = field(default_factory=lambda: TokenBucket(60, 120))
    cursor_bucket: TokenBucket = field(default_factory=lambda: TokenBucket(30, 30))


class Room:
    def __init__(self, name: str, store: Store):
        self.name, self.store = name, store
        self.state: State = store.load(name)
        self.clients: dict[str, Client] = {}
        self.dirty = False
        self.ops_since_flush = 0
        self.max_clock = max(
            [f[1] for o in self.state.values() for f in o["fields"].values()] + [0]
        )

    def add(self, c: Client) -> None:
        self.clients[c.id] = c

    def remove(self, cid: str) -> None:
        self.clients.pop(cid, None)
        if self.dirty:
            self.flush()

    def apply(self, op: dict) -> bool:
        changed = apply_op(self.state, op)
        if changed:
            self.dirty = True
            self.max_clock = max(self.max_clock, op["clock"])
        return changed

    def flush(self) -> None:
        if self.dirty:
            self.store.save(self.name, self.state)
            self.dirty = False
            self.ops_since_flush = 0

    async def broadcast(self, msg: dict, exclude: str | None = None) -> None:
        text = json.dumps(msg)
        dead = []
        for cid, c in self.clients.items():
            if cid == exclude:
                continue
            try:
                await c.ws.send_text(text)
            except Exception:
                dead.append(cid)
        for cid in dead:
            self.clients.pop(cid, None)


class Hub:
    def __init__(self, store: Store):
        self.store = store
        self.rooms: dict[str, Room] = {}

    def room(self, name: str) -> Room:
        if name not in self.rooms:
            self.rooms[name] = Room(name, self.store)
        return self.rooms[name]
