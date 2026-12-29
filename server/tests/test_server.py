import json

import pytest
from starlette.testclient import TestClient

from main import create_app
from room import TokenBucket


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "t.db")))


def send_op(ws, id, clock, author, fields=None, deleted=None):
    o = {"id": id, "clock": clock, "author": author, "fields": fields or {}}
    if deleted is not None:
        o["deleted"] = deleted
    ws.send_text(json.dumps({"t": "op", "op": o}))


def test_health(client):
    assert client.get("/health").json()["ok"] is True


def test_second_client_gets_snapshot_and_live_ops(client):
    with client.websocket_connect("/ws/room1?name=Ann") as a:
        snap_a = json.loads(a.receive_text())
        assert snap_a["t"] == "snapshot" and snap_a["state"] == {}
        send_op(a, "n1", 1, snap_a["you"], {"kind": "note", "x": 5, "y": 6, "text": "hi"})
        with client.websocket_connect("/ws/room1?name=Bo") as b:
            snap_b = json.loads(b.receive_text())
            assert snap_b["state"]["n1"]["fields"]["text"][0] == "hi"
            assert [p["name"] for p in snap_b["peers"]] == ["Ann"]
            join = json.loads(a.receive_text())
            assert join["t"] == "join" and join["name"] == "Bo"
            send_op(b, "n1", 2, snap_b["you"], {"x": 99})
            got = json.loads(a.receive_text())
            assert got["t"] == "op" and got["op"]["fields"] == {"x": 99}


def test_invalid_op_gets_error_and_is_not_applied(client):
    with client.websocket_connect("/ws/r2") as a:
        json.loads(a.receive_text())
        a.send_text(json.dumps({"t": "op", "op": {"id": "x", "clock": 1, "author": "u", "fields": {"evil": 1}}}))
        err = json.loads(a.receive_text())
        assert err["t"] == "error"
    with client.websocket_connect("/ws/r2") as b:
        assert json.loads(b.receive_text())["state"] == {}


def test_state_persists_across_server_restart(tmp_path):
    path = str(tmp_path / "p.db")
    c1 = TestClient(create_app(path))
    with c1.websocket_connect("/ws/keep") as a:
        me = json.loads(a.receive_text())["you"]
        send_op(a, "n1", 1, me, {"kind": "rect", "x": 1})
    c2 = TestClient(create_app(path))
    with c2.websocket_connect("/ws/keep") as b:
        snap = json.loads(b.receive_text())
        assert snap["state"]["n1"]["fields"]["kind"][0] == "rect"
        assert snap["clock"] == 1


def test_bad_room_name_rejected(client):
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/bad room!"):
            pass


def test_cursor_is_relayed_not_stored(client):
    with client.websocket_connect("/ws/r3?name=A") as a:
        json.loads(a.receive_text())
        with client.websocket_connect("/ws/r3?name=B") as b:
            me = json.loads(b.receive_text())["you"]
            json.loads(a.receive_text())  # join
            b.send_text(json.dumps({"t": "cursor", "x": 10, "y": 20}))
            cur = json.loads(a.receive_text())
            assert cur == {"t": "cursor", "id": me, "x": 10, "y": 20}


def test_op_rate_limit_triggers_error(client):
    with client.websocket_connect("/ws/r4") as a:
        me = json.loads(a.receive_text())["you"]
        for i in range(130):
            send_op(a, f"o{i}", i + 1, me, {"x": i})
        msgs = []
        a.send_text(json.dumps({"t": "cursor", "x": 1, "y": 1}))
        # drain: errors are queued for rate-limited ops
        got_rate_limited = False
        for _ in range(20):
            try:
                m = json.loads(a.receive_text())
            except Exception:
                break
            if m.get("t") == "error" and m["msg"] == "rate limited":
                got_rate_limited = True
                break
        assert got_rate_limited


def test_token_bucket_refills():
    t = [0.0]
    b = TokenBucket(rate=1, burst=2, now=lambda: t[0])
    assert b.allow() and b.allow() and not b.allow()
    t[0] = 1.0
    assert b.allow()
