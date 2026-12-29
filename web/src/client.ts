import { applyOp, mergeState, type Op, type State, type View, visible } from "./merge";

export interface Peer { id: string; name: string; color: string; x?: number; y?: number }
export type Status = "connecting" | "online" | "offline";

/** Owns the local replica, the socket, the Lamport clock and the offline queue. */
export class BoardClient {
  state: State = {};
  clock = 0;
  me = "";
  color = "#3b82f6";
  peers = new Map<string, Peer>();
  status: Status = "connecting";
  version = 0;
  private ws: WebSocket | null = null;
  private queue: Op[] = [];
  private listeners = new Set<() => void>();
  private retry = 0;
  private closed = false;
  private view: View = {};
  private viewVersion = -1;

  constructor(private room: string, private name: string, private url?: string) {
    this.connect();
  }

  subscribe = (fn: () => void) => {
    this.listeners.add(fn);
    return () => { this.listeners.delete(fn); };
  };
  getVersion = () => this.version;
  private emit() { this.version++; this.listeners.forEach((l) => l()); }

  get objects(): View {
    if (this.viewVersion !== this.version) { this.view = visible(this.state); this.viewVersion = this.version; }
    return this.view;
  }

  private endpoint() {
    if (this.url) return this.url;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    return `${proto}://${location.host}/ws/${this.room}?name=${encodeURIComponent(this.name)}`;
  }

  private connect() {
    if (this.closed) return;
    this.status = "connecting"; this.emit();
    const ws = new WebSocket(this.endpoint());
    this.ws = ws;
    ws.onmessage = (e) => this.onMessage(JSON.parse(e.data));
    ws.onclose = () => {
      this.status = "offline"; this.peers.clear(); this.emit();
      if (!this.closed) setTimeout(() => this.connect(), Math.min(10000, 500 * 2 ** this.retry++));
    };
  }

  private onMessage(m: any) {
    switch (m.t) {
      case "snapshot":
        this.retry = 0;
        this.me = m.you; this.color = m.color;
        this.clock = Math.max(this.clock, m.clock);
        mergeState(this.state, m.state);
        this.peers.clear();
        for (const p of m.peers) this.peers.set(p.id, p);
        this.status = "online";
        for (const op of this.queue.splice(0)) this.raw({ t: "op", op });
        break;
      case "op":
        this.clock = Math.max(this.clock, m.op.clock);
        applyOp(this.state, m.op);
        break;
      case "join": this.peers.set(m.id, { id: m.id, name: m.name, color: m.color }); break;
      case "leave": this.peers.delete(m.id); break;
      case "cursor": { const p = this.peers.get(m.id); if (p) { p.x = m.x; p.y = m.y; } break; }
    }
    this.emit();
  }

  private raw(msg: unknown) {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify(msg));
  }

  /** Apply locally first (optimistic), then send, or queue while offline. */
  edit(id: string, fields: Record<string, unknown>, deleted?: boolean) {
    const op: Op = { id, clock: ++this.clock, author: this.me || "local", fields };
    if (deleted !== undefined) op.deleted = deleted;
    applyOp(this.state, op);
    if (this.status === "online") this.raw({ t: "op", op }); else this.queue.push(op);
    this.emit();
  }

  cursor(x: number, y: number) { this.raw({ t: "cursor", x, y }); }
  close() { this.closed = true; this.ws?.close(); }
}
