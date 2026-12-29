# SyncBoard

A real-time collaborative whiteboard. Several people edit sticky notes, shapes and sketches at once, see each other's cursors live, and keep working through a dropped connection. Everyone ends up with the same board.

![Two people editing one board](docs/board.png)

**Stack:** React + TypeScript (SVG canvas) · FastAPI + WebSockets · SQLite · Vitest · pytest · Docker

## The interesting part: merging without a lock

When two people edit at the same time, someone's change has to win without anyone's board ending up different. SyncBoard treats every field of every object (`x`, `y`, `color`, `text`, ...) as a **last-writer-wins register** ordered by a **Lamport clock**, then the author id, then the value, so the order is total.

- **Per-field, not per-object:** if Ann moves a note while Bo recolors it, both changes survive.
- **Commutative, associative, idempotent:** replicas that have seen the same operations are identical, in any order, even with duplicates from retries.
- **Delete vs edit:** whichever is newer wins, so a delete never silently eats a newer edit.
- **Proven, not assumed:** randomized tests shuffle and duplicate 30 operations 40 times each, on both the Python server and the TypeScript client, and assert identical state. The same merge logic is implemented on both sides and tested on both.

```
 client A ──op──┐                       ┌──op── client B
   optimistic   ▼                       ▼   optimistic
   local apply  server (validate → merge → persist → broadcast)
                    │
              SQLite (per room)
```

## Robustness

- **Optimistic UI:** edits apply locally at once, then sync.
- **Offline queue:** edits made while disconnected are kept and sent on reconnect (exponential backoff). Verified end to end by killing the server mid-session.
- **Server validation:** field allowlist, type and range checks, size limits on text, points and messages.
- **Rate limiting:** token buckets per client for operations and cursor updates.
- **Persistence:** room state survives a server restart.

## Run it

```bash
# backend
cd server && pip install -r requirements.txt && python -m pytest -q
uvicorn main:app --port 8000

# frontend (dev, proxies /ws to :8000)
cd web && npm install && npm test && npm run dev
```

Or `docker build -t syncboard . && docker run -p 8000:8000 -v syncboard:/data syncboard` and open `http://localhost:8000`. Share the `?room=` link to invite someone.

Keys: `V` select · `N` note · `R` rectangle · `O` ellipse · `P` pen · `Del` delete. Scroll to zoom, drag the background to pan.

## Honest limits

- Text inside a note is one register, so two people typing in the same note at once is last-writer-wins, not character-level merging (a text CRDT such as RGA would fix that).
- One server process per room, no auth, no undo history yet.
- Freehand strokes can be selected but not moved.

## Tests

77 automated tests: 69 pytest (merge, validation, convergence, WebSocket sync, persistence, rate limiting) and 8 Vitest (client merge and convergence). A Playwright script drives two real browsers to check live sync, moves and cursors.
