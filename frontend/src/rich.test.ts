// Property tests for the inline emphasis renderer (fast-check). Run: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import fc from "fast-check";
import { parseInline, plainText } from "./rich.ts";

const join = (src: string) => parseInline(src).map((s) => s.text).join("");

test("the cases seen in real replies", () => {
  assert.deepEqual(parseInline("what if you're *boringly* wrong"),
    [{ kind: "text", text: "what if you're " }, { kind: "em", text: "boringly" }, { kind: "text", text: " wrong" }]);
  assert.deepEqual(parseInline("they *can't* be fully opened"),
    [{ kind: "text", text: "they " }, { kind: "em", text: "can't" }, { kind: "text", text: " be fully opened" }]);
  assert.deepEqual(parseInline("so the design *is* the hook"),
    [{ kind: "text", text: "so the design " }, { kind: "em", text: "is" }, { kind: "text", text: " the hook" }]);
  assert.deepEqual(parseInline("**this** matters").map((s) => s.kind), ["strong", "text"]);
  assert.deepEqual(parseInline("check `response.confidence` first").map((s) => s.kind), ["text", "code", "text"]);
  assert.deepEqual(parseInline("_really_ though").map((s) => s.kind), ["em", "text"]);
});

test("things that are not emphasis stay exactly as typed", () => {
  for (const s of ["5 * 3 = 15", "2*3*4", "a * b * c", "snake_case_name", "it*is*fine", "* not a list", "**", "*", "a ** b",
    "price: *", "*unclosed emphasis", "under_score and *one", "* spaced *"]) {
    assert.deepEqual(parseInline(s), s ? [{ kind: "text", text: s }] : [], s);
  }
});

test("no text is ever lost or invented: the only characters removed are paired markers", () => {
  fc.assert(fc.property(fc.string({ maxLength: 120 }), (s) => {
    const out = join(s);
    // the output is the input with some characters taken out, in order...
    const removed: string[] = [];
    let k = 0;
    for (const ch of s) { if (k < out.length && out[k] === ch) k += 1; else removed.push(ch); }
    assert.equal(k, out.length, "the output is not an in-order subsequence of the input");
    // ...and every character taken out is a marker
    assert.ok(removed.every((ch) => "*_`".includes(ch)), `removed non-markers: ${JSON.stringify(removed)}`);
    assert.ok(parseInline(s).every((sp) => sp.text.length > 0));
  }), { numRuns: 500 });
});

test("text with no marker characters comes back untouched, in one piece", () => {
  fc.assert(fc.property(fc.string({ maxLength: 200 }).filter((s) => !/[*_`]/.test(s) && s.length > 0), (s) => {
    assert.deepEqual(parseInline(s), [{ kind: "text", text: s }]);
  }), { numRuns: 300 });
});

test("a wrapped word always round-trips", () => {
  const word = fc.stringMatching(/^[a-z][a-z' ]{0,18}[a-z]$/);
  fc.assert(fc.property(word, fc.constantFrom("*", "_", "**", "`"), (w, m) => {
    const spans = parseInline(`see ${m}${w}${m} now`);
    const mid = spans.find((s) => s.kind !== "text");
    assert.ok(mid, `${m}${w}${m}`);
    assert.equal(mid.text, w);
    assert.equal(plainText(`see ${m}${w}${m} now`), `see ${w} now`);
  }), { numRuns: 300 });
});
