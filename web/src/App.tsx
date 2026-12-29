import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { BoardClient } from "./client";
import Board from "./Board";

const COLORS = ["#fde68a", "#fca5a5", "#a7f3d0", "#93c5fd", "#c4b5fd", "#f9a8d4"];

function randomRoom() {
  return Math.random().toString(36).slice(2, 8);
}

export default function App() {
  const params = new URLSearchParams(location.search);
  const room = params.get("room") ?? "";
  const [name, setName] = useState(localStorage.getItem("sb-name") ?? "");
  const [joined, setJoined] = useState(false);

  if (!room) {
    const r = randomRoom();
    history.replaceState(null, "", `?room=${r}`);
    return null;
  }
  if (!joined) {
    return (
      <div className="landing">
        <div className="card">
          <div className="logo">◆ SyncBoard</div>
          <h1>Think together, in real time.</h1>
          <p>Sticky notes, shapes and sketches that merge cleanly even when everyone edits at once or loses connection.</p>
          <input
            autoFocus placeholder="Your name" value={name} maxLength={24}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && name.trim() && go()}
          />
          <button disabled={!name.trim()} onClick={go}>Join board “{room}”</button>
        </div>
      </div>
    );
  }
  function go() {
    localStorage.setItem("sb-name", name.trim());
    setJoined(true);
  }
  return <Room room={room} name={name.trim()} />;
}

function Room({ room, name }: { room: string; name: string }) {
  const client = useMemo(() => new BoardClient(room, name), [room, name]);
  useEffect(() => () => client.close(), [client]);
  useSyncExternalStore(client.subscribe, client.getVersion);
  const [tool, setTool] = useState<"select" | "note" | "rect" | "ellipse" | "pen">("select");
  const [color, setColor] = useState(COLORS[0]);
  const [selected, setSelected] = useState<string | null>(null);
  const copied = useRef(false);
  const [, force] = useState(0);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).tagName === "TEXTAREA") return;
      if ((e.key === "Delete" || e.key === "Backspace") && selected) {
        client.edit(selected, {}, true);
        setSelected(null);
      }
      const map: Record<string, typeof tool> = { v: "select", n: "note", r: "rect", o: "ellipse", p: "pen" };
      if (map[e.key]) setTool(map[e.key]);
      if (e.key === "Escape") setSelected(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [client, selected]);

  const peers = [...client.peers.values()];
  const tools: [typeof tool, string, string][] = [
    ["select", "V", "▸"], ["note", "N", "▤"], ["rect", "R", "▭"], ["ellipse", "O", "◯"], ["pen", "P", "✎"],
  ];

  return (
    <div className="app">
      <header>
        <div className="logo"><span className="mark">◆</span> SyncBoard</div>
        <div className={`status ${client.status}`}>
          <span className="dot" />
          {client.status === "online" ? "Live" : client.status === "connecting" ? "Connecting…" : "Offline: edits will sync"}
        </div>
        <div className="spacer" />
        <div className="peers">
          <span className="peer" style={{ background: client.color }} title={`${name} (you)`}>{name[0]?.toUpperCase()}</span>
          {peers.map((p) => (
            <span key={p.id} className="peer" style={{ background: p.color }} title={p.name}>{p.name[0]?.toUpperCase()}</span>
          ))}
        </div>
        <button className="ghost" onClick={() => { navigator.clipboard?.writeText(location.href); copied.current = true; force((n) => n + 1); setTimeout(() => { copied.current = false; force((n) => n + 1); }, 1500); }}>
          {copied.current ? "Link copied ✓" : "Copy invite link"}
        </button>
      </header>
      <Board client={client} tool={tool} color={color} selected={selected} setSelected={setSelected} onPlaced={() => setTool("select")} />
      <nav className="toolbar">
        {tools.map(([t, key, icon]) => (
          <button key={t} className={tool === t ? "active" : ""} onClick={() => setTool(t)} title={`${t} (${key})`}>{icon}</button>
        ))}
        <span className="sep" />
        {COLORS.map((c) => (
          <button key={c} className={`swatch ${color === c ? "active" : ""}`} style={{ background: c }}
            onClick={() => { setColor(c); if (selected) client.edit(selected, { color: c }); }} />
        ))}
        <span className="sep" />
        <button disabled={!selected} onClick={() => { if (selected) { client.edit(selected, {}, true); setSelected(null); } }} title="Delete (Del)">🗑</button>
      </nav>
    </div>
  );
}
