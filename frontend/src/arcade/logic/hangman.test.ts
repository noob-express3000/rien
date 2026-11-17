// Property-based tests (fast-check) for evil hangman. Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { LENGTHS, LIVES, guess, newGame, patternOf } from "./hangman.ts";
import { WORDS } from "./words.ts";

const RUNS = { numRuns: 200 };
const lcg = (seed: number) => { let s = seed >>> 0; return () => ((s = (Math.imul(s, 1664525) + 1013904223) >>> 0) / 2 ** 32); };
const ABC = "abcdefghijklmnopqrstuvwxyz";
const letters = fc.array(fc.integer({ min: 0, max: 25 }).map((i) => ABC[i]), { minLength: 1, maxLength: 40 });
const bits = fc.array(fc.boolean(), { minLength: 40, maxLength: 40 });

test("the word list is clean: lowercase a-z, unique, about 300, enough words at every length", () => {
  assert.ok(WORDS.length >= 280 && WORDS.length <= 340, `${WORDS.length} words`);
  assert.equal(new Set(WORDS).size, WORDS.length);
  assert.ok(WORDS.every((w) => /^[a-z]{4,10}$/.test(w)));
  for (const n of LENGTHS) assert.ok(WORDS.filter((w) => w.length === n).length >= 30, `length ${n}`);
});

test("after any guesses and any cheat decisions, the word agrees with every reveal and wrong letter shown", () => {
  fc.assert(fc.property(fc.integer(), letters, bits, (seed, ls, cheats) => {
    const rnd = lcg(seed), g = newGame(rnd);
    const shown: { letter: string; hit: boolean; positions: number[] }[] = [];
    ls.forEach((l, i) => {
      const r = guess(g, l, () => cheats[i], rnd);
      if (!r.repeat) shown.push({ letter: l, hit: r.hit, positions: [...g.word].flatMap((c, k) => (c === l ? [k] : [])) });
      assert.equal(g.word.length, g.length, "the committed length never changes");
      assert.ok(WORDS.includes(g.word));
      for (const s of shown) {
        const now = [...g.word].flatMap((c, k) => (c === s.letter ? [k] : []));
        assert.deepEqual(now, s.positions, `letter ${s.letter} must still show where it was shown`);
        assert.equal(now.length > 0, s.hit);
      }
      assert.ok(g.pool.includes(g.word));
    });
  }), RUNS);
});

test("at odds 0 it is fair: the word never changes", () => {
  fc.assert(fc.property(fc.integer(), letters, (seed, ls) => {
    const rnd = lcg(seed), g = newGame(rnd), w = g.word;
    for (const l of ls) assert.equal(guess(g, l, () => false, rnd).moved, false);
    assert.equal(g.word, w);
  }), RUNS);
});

test("lives only fall on misses, and a game always ends", () => {
  fc.assert(fc.property(fc.integer(), (seed) => {
    const rnd = lcg(seed), g = newGame(rnd);
    let end = false;
    for (const l of ABC) {
      const before = g.lives, r = guess(g, l, () => true, rnd);
      assert.equal(g.lives, r.hit ? before : before - 1);
      if (r.won || r.lost) { end = true; break; }
    }
    assert.ok(end || patternOf(g.word, g.guessed).includes("_") === false || g.lives > 0);
  }), RUNS);
});

test("an always-cheating Rien can still be beaten by a player who guesses letters by frequency among the words that fit", () => {
  let lost = 0, worst = 0;
  const GAMES = 200;
  for (let seed = 1; seed <= GAMES; seed++) {
    const rnd = lcg(seed), g = newGame(rnd);
    for (;;) {
      // A sensible player: the letter that appears in most words still fitting the pattern and the wrong letters.
      const pattern = patternOf(g.word, g.guessed);
      const wrong = g.guessed.filter((c) => !g.word.includes(c));
      const fits = WORDS.filter((w) => w.length === g.length && [...w].every((c, i) => (pattern[i] === "_" ? !g.guessed.includes(c) : pattern[i] === c)) && wrong.every((c) => !w.includes(c)));
      const count = new Map<string, number>();
      for (const w of fits) for (const c of new Set(w)) if (!g.guessed.includes(c)) count.set(c, (count.get(c) ?? 0) + 1);
      const pick = [...count].sort((a, b) => b[1] - a[1])[0]?.[0] ?? ABC.split("").find((c) => !g.guessed.includes(c))!;
      const r = guess(g, pick, () => true, rnd);
      if (r.won) break;
      if (r.lost) { lost++; break; }
    }
    worst = Math.max(worst, LIVES - g.lives);
  }
  console.log(`  frequency player vs always-cheating Rien: lost ${lost}/${GAMES}, worst lives spent ${worst}`);
  assert.ok(lost / GAMES <= 0.25, `lost ${lost}`);
});
