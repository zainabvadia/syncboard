import { describe, expect, it } from "vitest";
import { applyOp, mergeState, visible, type Op, type State } from "./merge";

const run = (ops: Op[]) => { const s: State = {}; ops.forEach((o) => applyOp(s, structuredClone(o))); return s; };
const op = (id: string, clock: number, author: string, fields: Record<string, unknown> = {}, deleted?: boolean): Op =>
  ({ id, clock, author, fields, ...(deleted === undefined ? {} : { deleted }) });

function rng(seed: number) { let s = seed; return () => (s = (s * 1664525 + 1013904223) % 2 ** 32) / 2 ** 32; }

describe("merge", () => {
  it("later clock wins", () => {
    expect(visible(run([op("a", 1, "u1", { kind: "note", x: 1 }), op("a", 2, "u2", { x: 2 })])).a.x).toBe(2);
  });
  it("late older op is ignored", () => {
    expect(visible(run([op("a", 5, "u1", { kind: "note", x: 5 }), op("a", 2, "u2", { x: 2 })])).a.x).toBe(5);
  });
  it("ties break on author", () => {
    const a = run([op("a", 3, "alice", { x: 1 }), op("a", 3, "bob", { x: 2 })]);
    const b = run([op("a", 3, "bob", { x: 2 }), op("a", 3, "alice", { x: 1 })]);
    expect(a).toEqual(b);
  });
  it("different fields merge", () => {
    const v = visible(run([op("a", 1, "u1", { kind: "note", x: 5 }), op("a", 1, "u2", { color: "#fff" })]));
    expect(v.a).toMatchObject({ x: 5, color: "#fff" });
  });
  it("is idempotent", () => {
    const s: State = {};
    expect(applyOp(s, op("a", 1, "u", { x: 1 }))).toBe(true);
    expect(applyOp(s, op("a", 1, "u", { x: 1 }))).toBe(false);
  });
  it("delete hides, newer edit revives", () => {
    const s = run([op("a", 1, "u", { kind: "note" }), op("a", 2, "u", {}, true)]);
    expect(visible(s).a).toBeUndefined();
    applyOp(s, op("a", 3, "v", { x: 1 }));
    expect(visible(s).a).toBeDefined();
  });
  it("converges for any delivery order, with duplicates", () => {
    for (let seed = 1; seed <= 40; seed++) {
      const r = rng(seed);
      const ops: Op[] = [];
      for (let i = 0; i < 30; i++) {
        const fields: Record<string, unknown> = { kind: "note" };
        for (const k of ["x", "y", "w"]) if (r() < 0.5) fields[k] = Math.floor(r() * 100);
        ops.push(op(["a", "b", "c"][Math.floor(r() * 3)], Math.floor(r() * 12), ["u1", "u2", "u3"][Math.floor(r() * 3)], fields, r() < 0.2 ? r() < 0.5 : undefined));
      }
      const ref = run(ops);
      for (let t = 0; t < 5; t++) {
        const shuffled = [...ops, ...ops.slice(0, 5)].sort(() => r() - 0.5);
        expect(run(shuffled)).toEqual(ref);
      }
    }
  });
  it("mergeState folds a snapshot into local state", () => {
    const local = run([op("a", 1, "u", { kind: "note", x: 1 })]);
    const remote = run([op("a", 2, "v", { x: 9 }), op("b", 1, "v", { kind: "rect" })]);
    mergeState(local, remote);
    expect(visible(local)).toMatchObject({ a: { x: 9 }, b: { kind: "rect" } });
  });
});
