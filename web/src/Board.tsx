import { useEffect, useRef, useState } from "react";
import type { BoardClient } from "./client";

type Tool = "select" | "note" | "rect" | "ellipse" | "pen";
interface Props {
  client: BoardClient; tool: Tool; color: string;
  selected: string | null; setSelected: (id: string | null) => void;
  onPlaced: () => void;
}
type Drag =
  | { kind: "move"; id: string; dx: number; dy: number }
  | { kind: "pan"; sx: number; sy: number; ox: number; oy: number }
  | { kind: "draw"; id: string; x0: number; y0: number }
  | { kind: "pen"; id: string; pts: [number, number][] };

const uid = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4);

export default function Board({ client, tool, color, selected, setSelected, onPlaced }: Props) {
  const svg = useRef<SVGSVGElement>(null);
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const [drag, setDrag] = useState<Drag | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const lastSend = useRef(0);
  const objs = client.objects;

  const toWorld = (e: { clientX: number; clientY: number }) => {
    const r = svg.current!.getBoundingClientRect();
    return { x: (e.clientX - r.left - view.x) / view.k, y: (e.clientY - r.top - view.y) / view.k };
  };

  useEffect(() => {
    const el = svg.current!;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const r = el.getBoundingClientRect();
      const mx = e.clientX - r.left, my = e.clientY - r.top;
      setView((v) => {
        const k = Math.min(3, Math.max(0.25, v.k * Math.exp(-e.deltaY * 0.0015)));
        return { k, x: mx - ((mx - v.x) / v.k) * k, y: my - ((my - v.y) / v.k) * k };
      });
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, []);

  const throttled = (fn: () => void, ms = 40) => {
    const now = performance.now();
    if (now - lastSend.current > ms) { lastSend.current = now; fn(); }
  };

  const down = (e: React.PointerEvent, id?: string) => {
    if (editing) return;
    (e.currentTarget as Element).setPointerCapture?.(e.pointerId);
    const p = toWorld(e);
    if (id && tool === "select") {
      e.stopPropagation();
      setSelected(id);
      const o = objs[id];
      setDrag({ kind: "move", id, dx: p.x - (o.x ?? 0), dy: p.y - (o.y ?? 0) });
      return;
    }
    if (tool === "select") {
      setSelected(null);
      setDrag({ kind: "pan", sx: e.clientX, sy: e.clientY, ox: view.x, oy: view.y });
    } else if (tool === "note") {
      const nid = uid();
      client.edit(nid, { kind: "note", x: p.x - 80, y: p.y - 60, w: 160, h: 120, color, text: "" });
      setSelected(nid); setTimeout(() => setEditing(nid), 60); onPlaced();
    } else if (tool === "rect" || tool === "ellipse") {
      const nid = uid();
      client.edit(nid, { kind: tool, x: p.x, y: p.y, w: 1, h: 1, color });
      setDrag({ kind: "draw", id: nid, x0: p.x, y0: p.y });
    } else if (tool === "pen") {
      const nid = uid();
      setDrag({ kind: "pen", id: nid, pts: [[p.x, p.y]] });
    }
  };

  const move = (e: React.PointerEvent) => {
    const p = toWorld(e);
    throttled(() => client.cursor(p.x, p.y), 33);
    if (!drag) return;
    if (drag.kind === "pan") setView((v) => ({ ...v, x: drag.ox + e.clientX - drag.sx, y: drag.oy + e.clientY - drag.sy }));
    else if (drag.kind === "move") {
      const o = objs[drag.id];
      if (o?.kind === "pen") return;
      throttled(() => client.edit(drag.id, { x: p.x - drag.dx, y: p.y - drag.dy }));
    } else if (drag.kind === "draw") {
      throttled(() => client.edit(drag.id, {
        x: Math.min(drag.x0, p.x), y: Math.min(drag.y0, p.y),
        w: Math.max(1, Math.abs(p.x - drag.x0)), h: Math.max(1, Math.abs(p.y - drag.y0)),
      }));
    } else if (drag.kind === "pen") {
      drag.pts.push([Math.round(p.x), Math.round(p.y)]);
      setDrag({ ...drag });
    }
  };

  const up = (e: React.PointerEvent) => {
    if (drag?.kind === "move") { const p = toWorld(e); client.edit(drag.id, { x: p.x - drag.dx, y: p.y - drag.dy }); }
    if (drag?.kind === "draw") {
      const p = toWorld(e);
      client.edit(drag.id, {
        x: Math.min(drag.x0, p.x), y: Math.min(drag.y0, p.y),
        w: Math.max(40, Math.abs(p.x - drag.x0)), h: Math.max(40, Math.abs(p.y - drag.y0)),
      });
      setSelected(drag.id); onPlaced();
    }
    if (drag?.kind === "pen" && drag.pts.length > 1) {
      client.edit(drag.id, { kind: "pen", x: 0, y: 0, color: "#e2e8f0", points: drag.pts.slice(0, 2000) });
    }
    setDrag(null);
  };

  const ids = Object.keys(objs).sort((a, b) => (objs[a].z ?? 0) - (objs[b].z ?? 0));
  const gridSize = 24 * view.k;

  return (
    <svg ref={svg} className="board" onPointerDown={(e) => down(e)} onPointerMove={move} onPointerUp={up}
      style={{ cursor: tool === "select" ? (drag?.kind === "pan" ? "grabbing" : "default") : "crosshair" }}>
      <defs>
        <pattern id="dots" width={gridSize} height={gridSize} patternUnits="userSpaceOnUse" x={view.x} y={view.y}>
          <circle cx={1} cy={1} r={1} fill="rgba(148,163,184,.35)" />
        </pattern>
        <filter id="shadow" x="-20%" y="-20%" width="140%" height="150%">
          <feDropShadow dx="0" dy="6" stdDeviation="8" floodColor="#000" floodOpacity=".35" />
        </filter>
      </defs>
      <rect width="100%" height="100%" fill="url(#dots)" />
      <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
        {ids.map((id) => {
          const o = objs[id];
          const sel = selected === id;
          const common = { onPointerDown: (e: React.PointerEvent) => down(e, id), onDoubleClick: () => o.kind === "note" && setEditing(id) };
          if (o.kind === "pen")
            return <polyline key={id} points={(o.points ?? []).map((p: number[]) => p.join(",")).join(" ")} fill="none"
              stroke={o.color ?? "#e2e8f0"} strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" {...common} />;
          if (o.kind === "ellipse")
            return <ellipse key={id} cx={o.x + o.w / 2} cy={o.y + o.h / 2} rx={o.w / 2} ry={o.h / 2} fill={o.color} fillOpacity={0.85}
              stroke={sel ? "#fff" : "none"} strokeWidth={2} strokeDasharray={sel ? "6 4" : undefined} filter="url(#shadow)" {...common} />;
          if (o.kind === "rect")
            return <rect key={id} x={o.x} y={o.y} width={o.w} height={o.h} rx={10} fill={o.color} fillOpacity={0.85}
              stroke={sel ? "#fff" : "none"} strokeWidth={2} strokeDasharray={sel ? "6 4" : undefined} filter="url(#shadow)" {...common} />;
          return (
            <g key={id} {...common}>
              <rect x={o.x} y={o.y} width={o.w ?? 160} height={o.h ?? 120} rx={6} fill={o.color ?? "#fde68a"} filter="url(#shadow)"
                stroke={sel ? "#fff" : "none"} strokeWidth={2} strokeDasharray={sel ? "6 4" : undefined} />
              {editing === id ? (
                <foreignObject x={o.x + 8} y={o.y + 8} width={(o.w ?? 160) - 16} height={(o.h ?? 120) - 16}>
                  <textarea ref={(el) => el?.focus()} defaultValue={o.text ?? ""} className="note-edit"
                    onBlur={(e) => { client.edit(id, { text: e.target.value.slice(0, 500) }); setEditing(null); }}
                    onPointerDown={(e) => e.stopPropagation()} />
                </foreignObject>
              ) : (
                <foreignObject x={o.x + 10} y={o.y + 8} width={(o.w ?? 160) - 20} height={(o.h ?? 120) - 16} style={{ pointerEvents: "none" }}>
                  <div className="note-text">{o.text || <span className="hint">Double-click to write</span>}</div>
                </foreignObject>
              )}
            </g>
          );
        })}
        {drag?.kind === "pen" && (
          <polyline points={drag.pts.map((p) => p.join(",")).join(" ")} fill="none" stroke="#e2e8f0" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" />
        )}
        {[...client.peers.values()].filter((p) => p.x !== undefined).map((p) => (
          <g key={p.id} className="cursor" style={{ transform: `translate(${p.x}px, ${p.y}px)` }}>
            <path d="M0 0 L0 17 L4.5 13 L8 21 L11 19.5 L7.5 12 L13 12 Z" fill={p.color} stroke="#0f172a" strokeWidth={1} />
            <g transform="translate(14 18)">
              <rect rx={8} width={p.name.length * 7.5 + 14} height={18} fill={p.color} />
              <text x={7} y={13} fontSize={11} fontWeight={600} fill="#0f172a">{p.name}</text>
            </g>
          </g>
        ))}
      </g>
    </svg>
  );
}
