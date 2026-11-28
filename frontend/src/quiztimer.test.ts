import assert from "node:assert/strict";
import { test } from "node:test";
import { barFraction, startQuestion, type Timers } from "./quiztimer.ts";

function fake() {
  let now = 0, id = 0;
  const q = new Map<number, { at: number; f: () => void }>();
  const timers: Timers = { set: (f, ms) => { q.set(++id, { at: now + ms, f }); return id; }, clear: (h) => { q.delete(h as number); } };
  const advance = (ms: number) => {
    const end = now + ms;
    for (;;) {
      const next = [...q.entries()].filter(([, v]) => v.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
      if (!next) break;
      q.delete(next[0]); now = next[1].at; next[1].f();
    }
    now = end;
  };
  return { timers, advance };
}

test("a pick settles at once and advances after the feedback pause", () => {
  const f = fake(); const log: string[] = [];
  const c = startQuestion((p) => log.push(p ? "pick" : "timeout"), () => log.push("next"), { timers: f.timers });
  f.advance(3000);
  assert.equal(c.pick(), true);
  assert.deepEqual(log, ["pick"]);
  f.advance(900);
  assert.deepEqual(log, ["pick", "next"]);
  f.advance(20_000);
  assert.deepEqual(log, ["pick", "next"], "the 10 s timeout never fires after a pick");
});

test("no pick: timeout at 10 s, then advance", () => {
  const f = fake(); const log: string[] = [];
  const c = startQuestion((p) => log.push(p ? "pick" : "timeout"), () => log.push("next"), { timers: f.timers });
  f.advance(9999);
  assert.deepEqual(log, []);
  f.advance(1);
  assert.deepEqual(log, ["timeout"]);
  assert.equal(c.pick(), false, "a late tap is ignored");
  f.advance(900);
  assert.deepEqual(log, ["timeout", "next"]);
});

test("a second tap does not settle twice", () => {
  const f = fake(); let n = 0;
  const c = startQuestion(() => { n++; }, () => undefined, { timers: f.timers });
  c.pick(); c.pick();
  assert.equal(n, 1);
});

test("cancel stops everything", () => {
  const f = fake(); const log: string[] = [];
  const c = startQuestion(() => { log.push("s"); }, () => { log.push("a"); }, { timers: f.timers });
  c.cancel(); f.advance(30_000);
  assert.equal(log.length, 0);
  const d = startQuestion(() => { log.push("s"); }, () => { log.push("a"); }, { timers: f.timers });
  d.pick(); d.cancel(); f.advance(30_000);
  assert.deepEqual(log, ["s"]);
});

test("the bar moves in at most one step per second", () => {
  assert.equal(barFraction(0), 1);
  assert.equal(barFraction(999), 1);
  assert.equal(barFraction(1000), 0.9);
  assert.equal(barFraction(10_000), 0);
  assert.equal(barFraction(99_999), 0);
  const values = new Set<number>();
  for (let t = 0; t <= 10_000; t += 10) values.add(barFraction(t));
  assert.equal(values.size, 11);
});
