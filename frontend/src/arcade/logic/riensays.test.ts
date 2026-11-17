// Property-based tests (fast-check) for Rien says. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { isRienSays, judge, LIVES, next, nastyNow, PADS, perfect, score, start, TARGET, type Game, type Instruction, type Response } from "./riensays.ts";
import { seeded } from "./mazecore.ts";

const RUNS = { numRuns: 400 };
const gen = fc.record({ seed: fc.integer(), nasty: fc.boolean() });
const answers: Response[] = ["none", ...PADS.map((p) => p.id)];

test("an instruction is to be obeyed exactly when it begins with RIEN SAYS", () => {
  fc.assert(fc.property(gen, ({ seed, nasty }) => {
    const rnd = seeded(seed);
    for (let k = 0; k < 40; k++) {
      const i = next(rnd, nasty);
      assert.equal(i.obey, isRienSays(i.text), i.text);
    }
  }), RUNS);
});

test("the judge: the right pad (or nothing) is correct and every other answer is wrong, for every instruction", () => {
  fc.assert(fc.property(gen, ({ seed, nasty }) => {
    const rnd = seeded(seed);
    for (let k = 0; k < 40; k++) {
      const i = next(rnd, nasty);
      const right = answers.filter((a) => judge(i, a));
      assert.equal(right.length, 1, `${i.text}: exactly one right answer`);
      assert.equal(right[0], perfect(i));
      if (!i.obey) assert.equal(i.expect, null, "ignored instructions expect no tap");
      if (i.obey && i.expect) assert.ok(PADS.some((p) => p.id === i.expect));
    }
  }), RUNS);
});

test("mismatched-ink instructions: the word and the ink differ, and the answer is the word's colour or the ink's, as asked", () => {
  fc.assert(fc.property(fc.integer(), (seed) => {
    const rnd = seeded(seed);
    let seen = 0;
    for (let k = 0; k < 200; k++) {
      const i = next(rnd, true);
      if (!i.word) continue;
      seen += 1;
      assert.notEqual(i.word.id, i.word.ink);
      if (i.obey) assert.equal(i.expect, i.text.endsWith("WORD") ? i.word.id : i.word.ink);
    }
    assert.ok(seen > 0);
  }), RUNS);
});

test("the plain wording never uses the nasty kinds, and gives the answer in the text", () => {
  fc.assert(fc.property(fc.integer(), (seed) => {
    const rnd = seeded(seed);
    for (let k = 0; k < 60; k++) {
      const i = next(rnd, false);
      assert.ok(!i.nasty && !i.word);
      if (i.expect) assert.ok(i.text.toLowerCase().includes(PADS.find((p) => p.id === i.expect)?.word.toLowerCase() ?? "?"));
    }
  }), RUNS);
});

test("a perfect player always wins, in exactly the target, however nasty the director is", () => {
  fc.assert(fc.property(gen, ({ seed, nasty }) => {
    const rnd = seeded(seed);
    let g: Game = start();
    let n = 0;
    while (!g.done) { const i = next(rnd, nasty); g = score(g, judge(i, perfect(i))); n += 1; assert.ok(n <= TARGET); }
    assert.ok(g.won);
    assert.equal(n, TARGET);
    assert.equal(g.lives, LIVES);
  }), RUNS);
});

test("a player who is wrong every time loses after exactly LIVES answers; any mix ends, and never both won and out of lives", () => {
  assert.equal(((): number => { let g = start(), n = 0; while (!g.done) { g = score(g, false); n += 1; } return n; })(), LIVES);
  fc.assert(fc.property(fc.array(fc.boolean(), { maxLength: 100 }), (list) => {
    let g = start();
    for (const ok of list) g = score(g, ok);
    assert.ok(g.lives >= 0 && g.right <= TARGET);
    assert.ok(!(g.won && g.lives <= 0 && g.right < TARGET));
    if (g.done) assert.ok(g.won ? g.right === TARGET : g.lives === 0);
  }), RUNS);
});

test("both kinds of instruction come up often enough to play (some to tap, some to ignore)", () => {
  fc.assert(fc.property(gen, ({ seed, nasty }) => {
    const rnd = seeded(seed);
    const list: Instruction[] = Array.from({ length: 200 }, () => next(rnd, nasty));
    const obeyed = list.filter((i) => i.obey).length;
    assert.ok(obeyed > 60 && obeyed < 160);
  }), { numRuns: 100 });
});

test("persistence softens it: with no cheat it is never nasty, and each mistake makes a nasty one less likely", () => {
  fc.assert(fc.property(fc.integer(), (seed) => {
    const rnd = seeded(seed);
    for (let m = 0; m < 5; m++) assert.equal(nastyNow(false, m, rnd), false);
    const count = (m: number) => { const r = seeded(seed); let n = 0; for (let k = 0; k < 300; k++) if (nastyNow(true, m, r)) n += 1; return n; };
    assert.ok(count(0) === 300 && count(1) < count(0) && count(3) <= count(1));
  }), RUNS);
});
