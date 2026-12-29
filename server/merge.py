"""Conflict-free merge logic for board objects.

Every object is a map of fields. Each field is a last-writer-wins register
tagged with a Lamport clock and the author id, so any two replicas that have
seen the same set of operations end in the same state, whatever order the
operations arrived in. Merging is commutative, associative and idempotent.
"""
from __future__ import annotations

import json
from typing import Any

ALLOWED_FIELDS = {
    "kind", "x", "y", "w", "h", "color", "text", "points", "z",
}
KINDS = {"note", "rect", "ellipse", "pen"}
MAX_TEXT = 500
MAX_POINTS = 2000
MAX_COORD = 100_000
MAX_ID = 64

State = dict[str, dict[str, Any]]


class InvalidOp(ValueError):
    pass


def _num(v: Any, name: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise InvalidOp(f"{name} must be a number")
    if abs(v) > MAX_COORD:
        raise InvalidOp(f"{name} out of range")
    return v


def validate_op(op: Any) -> dict:
    """Return a cleaned copy of op or raise InvalidOp."""
    if not isinstance(op, dict):
        raise InvalidOp("op must be an object")
    oid = op.get("id")
    if not isinstance(oid, str) or not 0 < len(oid) <= MAX_ID:
        raise InvalidOp("bad id")
    clock = op.get("clock")
    author = op.get("author")
    if isinstance(clock, bool) or not isinstance(clock, int) or clock < 0:
        raise InvalidOp("bad clock")
    if not isinstance(author, str) or not 0 < len(author) <= MAX_ID:
        raise InvalidOp("bad author")
    clean: dict[str, Any] = {"id": oid, "clock": clock, "author": author}
    fields = op.get("fields", {})
    if not isinstance(fields, dict):
        raise InvalidOp("fields must be an object")
    out_fields: dict[str, Any] = {}
    for name, value in fields.items():
        if name not in ALLOWED_FIELDS:
            raise InvalidOp(f"unknown field {name}")
        if name == "kind":
            if value not in KINDS:
                raise InvalidOp("bad kind")
        elif name == "color":
            if not isinstance(value, str) or len(value) > 20:
                raise InvalidOp("bad color")
        elif name == "text":
            if not isinstance(value, str) or len(value) > MAX_TEXT:
                raise InvalidOp("bad text")
        elif name == "points":
            if not isinstance(value, list) or len(value) > MAX_POINTS:
                raise InvalidOp("bad points")
            for p in value:
                if not (isinstance(p, list) and len(p) == 2):
                    raise InvalidOp("bad point")
                _num(p[0], "point"), _num(p[1], "point")
        else:
            _num(value, name)
        out_fields[name] = value
    clean["fields"] = out_fields
    if "deleted" in op:
        if not isinstance(op["deleted"], bool):
            raise InvalidOp("deleted must be boolean")
        clean["deleted"] = op["deleted"]
    return clean


def _key(clock: int, author: str, value: Any) -> tuple:
    # Total order: clock, then author, then the value itself. The value tiebreak
    # only matters if a buggy or hostile client reuses a (clock, author) pair.
    return (clock, author, json.dumps(value, sort_keys=True))


def _wins(clock: int, author: str, value: Any, cur: list) -> bool:
    return _key(clock, author, value) > _key(cur[1], cur[2], cur[0])


def apply_op(state: State, op: dict) -> bool:
    """Merge a validated op into state. Returns True if anything changed."""
    obj = state.setdefault(op["id"], {"fields": {}, "deleted": [False, -1, ""]})
    changed = False
    for name, value in op.get("fields", {}).items():
        cur = obj["fields"].get(name)
        if cur is None or _wins(op["clock"], op["author"], value, cur):
            obj["fields"][name] = [value, op["clock"], op["author"]]
            changed = True
    if "deleted" in op and _wins(op["clock"], op["author"], op["deleted"], obj["deleted"]):
        obj["deleted"] = [op["deleted"], op["clock"], op["author"]]
        changed = True
    return changed


def visible(state: State) -> dict[str, dict[str, Any]]:
    """Plain view of live objects: id -> {field: value}.

    An object is hidden only if its delete is newer than every field edit, so
    "delete" and "edit" resolve by whichever happened later.
    """
    out = {}
    for oid, obj in state.items():
        d = obj["deleted"]
        if d[0]:
            newest = max(((f[1], f[2]) for f in obj["fields"].values()), default=(-1, ""))
            if (d[1], d[2]) >= newest:
                continue
        out[oid] = {k: v[0] for k, v in obj["fields"].items()}
    return out
