import assert from "node:assert/strict";
import { test } from "node:test";
import { ASK_MAX_FINDINGS, ASK_MAX_HISTORY, ASK_MAX_QUESTION, ASK_MAX_TURN, askBody } from "./askpayload.ts";

const finding = (i: number) => ({ speaker: "Sam", name: "scarcity and urgency", quote: `only today ${i}`, why: "a deadline", other_reading: "a real offer",
  label: "SCARCITY", pos: 40, line: 3 });

test("only the fields the server accepts are sent, so the strict request model never rejects a finding", () => {
  const b = askBody("  why?  ", "Sam: hi", [finding(1)]);
  assert.deepEqual(Object.keys(b).sort(), ["findings", "history", "question", "text"]);
  assert.deepEqual(Object.keys(b.findings[0]).sort(), ["name", "other_reading", "quote", "speaker", "why"]);
  assert.equal(b.question, "why?");
});

test("the question, the findings and the fields are bounded like the server's", () => {
  const many = Array.from({ length: 200 }, (_, i) => finding(i));
  const b = askBody("x".repeat(5000), "Sam: hi", many);
  assert.equal(b.question.length, ASK_MAX_QUESTION);
  assert.equal(b.findings.length, ASK_MAX_FINDINGS);
  assert.equal(askBody("q", "t", [{ ...finding(1), quote: "y".repeat(900) }]).findings[0].quote.length, 400);
});

test("a finding with no other reading still sends a string", () => {
  const f = { ...finding(1), other_reading: undefined as unknown as string };
  assert.equal(askBody("q", "t", [f]).findings[0].other_reading, "");
});

test("the thread so far is sent back as history, oldest first, and empty for a first question", () => {
  assert.deepEqual(askBody("q", "t", []).history, []);
  const h = [{ role: "you" as const, text: "why?" }, { role: "rien" as const, text: "a deadline." }];
  assert.deepEqual(askBody("and?", "t", [], h).history, h);
});

test("only the last turns are sent, each bounded like the server's", () => {
  const h = Array.from({ length: 20 }, (_, i) => ({ role: (i % 2 ? "rien" : "you") as "you" | "rien", text: `turn ${i}` }));
  const b = askBody("q", "t", [], h);
  assert.equal(b.history.length, ASK_MAX_HISTORY);
  assert.equal(b.history[0].text, "turn 12");
  assert.equal(b.history.at(-1)?.text, "turn 19");
  assert.equal(askBody("q", "t", [], [{ role: "rien", text: "z".repeat(5000) }]).history[0].text.length, ASK_MAX_TURN);
});
