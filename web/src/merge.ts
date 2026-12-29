// Mirror of server/merge.py: per-field last-writer-wins registers ordered by
// (Lamport clock, author, value). Same inputs in any order give the same state.

export type Stamp<T = unknown> = [T, number, string];
export interface Obj {
  fields: Record<string, Stamp>;
  deleted: Stamp<boolean>;
}
export type State = Record<string, Obj>;
export interface Op {
  id: string;
  clock: number;
  author: string;
  fields?: Record<string, unknown>;
  deleted?: boolean;
}

const cmp = (c1: number, a1: string, v1: unknown, c2: number, a2: string, v2: unknown): number => {
  if (c1 !== c2) return c1 < c2 ? -1 : 1;
  if (a1 !== a2) return a1 < a2 ? -1 : 1;
  const s1 = JSON.stringify(v1), s2 = JSON.stringify(v2);
  return s1 === s2 ? 0 : s1 < s2 ? -1 : 1;
};

export function applyOp(state: State, op: Op): boolean {
  const obj = (state[op.id] ??= { fields: {}, deleted: [false, -1, ""] });
  let changed = false;
  for (const [name, value] of Object.entries(op.fields ?? {})) {
    const cur = obj.fields[name];
    if (!cur || cmp(op.clock, op.author, value, cur[1], cur[2], cur[0]) > 0) {
      obj.fields[name] = [value, op.clock, op.author];
      changed = true;
    }
  }
  if (op.deleted !== undefined) {
    const d = obj.deleted;
    if (cmp(op.clock, op.author, op.deleted, d[1], d[2], d[0]) > 0) {
      obj.deleted = [op.deleted, op.clock, op.author];
      changed = true;
    }
  }
  return changed;
}

/** Merge a whole remote snapshot into local state (used on reconnect). */
export function mergeState(local: State, remote: State): void {
  for (const [id, o] of Object.entries(remote)) {
    const fields: Record<string, unknown> = {};
    for (const [k, [v, c, a]] of Object.entries(o.fields)) applyOp(local, { id, clock: c, author: a, fields: { [k]: v } });
    void fields;
    const [del, c, a] = o.deleted;
    if (c >= 0) applyOp(local, { id, clock: c, author: a, deleted: del });
  }
}

export type View = Record<string, Record<string, any>>;

export function visible(state: State): View {
  const out: View = {};
  for (const [id, o] of Object.entries(state)) {
    const d = o.deleted;
    if (d[0]) {
      let nc = -1, na = "";
      for (const f of Object.values(o.fields)) {
        if (f[1] > nc || (f[1] === nc && f[2] > na)) [nc, na] = [f[1], f[2]];
      }
      if (d[1] > nc || (d[1] === nc && d[2] >= na)) continue;
    }
    if (!o.fields.kind) continue;
    out[id] = Object.fromEntries(Object.entries(o.fields).map(([k, v]) => [k, v[0]]));
  }
  return out;
}
