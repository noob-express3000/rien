import assert from "node:assert/strict";
import { test } from "node:test";
import { ASK_MAX_FINDINGS, ASK_MAX_QUESTION, askBody } from "./askpayload.ts";

const finding = (i: number) => ({ speaker: "Sam", name: "scarcity and urgency", quote: `only today ${i}`, why: "a deadline", other_reading: "a real offer",
  label: "SCARCITY", pos: 40, line: 3 });

test("only the fields the server accepts are sent, so the strict request model never rejects a finding", () => {
  const b = askBody("  why?  ", "Sam: hi", [finding(1)]);
  assert.deepEqual(Object.keys(b).sort(), ["findings", "question", "text"]);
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
