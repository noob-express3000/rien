import assert from "node:assert/strict";
import { test } from "node:test";
import { parseChat, placeFinding } from "./chatparse.ts";

const f = (quote: string, line?: number) => ({ quote, speaker: "", label: "X", name: "x", why: "", other_reading: "", line });

test("one message per labelled line, continuation lines join, neutral sides when nobody is labelled Me/You", () => {
  const { msgs, lineMsg } = parseChat("\r\n\r\nSam: hi\r\nthere\r\nAlex: hello\r\n\r\n[21/11/2026, 10:15] Sam: bye");
  assert.deepEqual(msgs.map((m) => [m.speaker, m.text, m.side]), [["Sam", "hi\nthere", "a"], ["Alex", "hello", "b"], ["Sam", "bye", "a"]]);
  assert.deepEqual(lineMsg, [0, 0, 1, 1, 2]);  // blank lines at the start are trimmed, as the server does
});

test("an unlabelled chat is one message per line", () => {
  assert.equal(parseChat("a\nb\nc").msgs.length, 3);
});

test("a finding goes by its line, else by its quote with placeholders as wildcards, else it is not placed", () => {
  const { msgs, lineMsg } = parseChat("Sam: hi\nAlex: mail me at bob@example.com today\nSam: bye");
  assert.equal(placeFinding(f("whatever", 2), msgs, lineMsg), 2);
  assert.equal(placeFinding(f("mail me at {EMAIL} today"), msgs, lineMsg), 1);
  assert.equal(placeFinding(f("never said this"), msgs, lineMsg), null);
});

test("two real names and no Me/You: case and spacing do not make a new person, both sides neutral, never \"ai\"", () => {
  const { msgs } = parseChat("Sam: a\nalex: b\nSAM: c\n  Jo : d\nAlex: e");
  assert.deepEqual(msgs.map((m) => m.side), ["a", "b", "a", "b", "b"]);
});

test("a line before the first name is neutral when roles are unknown", () => {
  assert.deepEqual(parseChat("intro line\nSam: a\nAlex: b").msgs.map((m) => m.side), ["b", "a", "b"]);
});

test("a Me or You label (any case) is the reader whoever speaks first", () => {
  for (const label of ["Me", "me", "YOU", " you "]) {
    const r = parseChat(`Sam: a\n${label}: b\nsam: c`);
    assert.deepEqual(r.msgs.map((m) => m.side), ["ai", "me", "ai"], label);
  }
  assert.deepEqual(parseChat("Me: a\nSam: b").msgs.map((m) => m.side), ["me", "ai"]);
  assert.deepEqual(parseChat("[21/11/2026, 10:15] Sam: a\n21/11/2026, 10:16 - You: b").msgs.map((m) => m.side), ["ai", "me"]);
});

test("an orphan line before a self-labelled chat sits with the other side", () => {
  assert.deepEqual(parseChat("intro\nSam: a\nMe: b").msgs.map((m) => m.side), ["ai", "ai", "me"]);
});

test("two self-labels (Me and You) say nothing reliable, so the sides are neutral", () => {
  assert.deepEqual(parseChat("Me: a\nYou: b").msgs.map((m) => m.side), ["a", "b"]);
});

test("one named speaker is just one side", () => {
  assert.deepEqual(parseChat("Sam: a\nSam: b").msgs.map((m) => m.side), ["a", "a"]);
});

test("one named speaker who is not a self-label is neutral, never \"me\"; a lone self-label is still \"me\"", () => {
  assert.deepEqual(parseChat("Sam: hi\nSam: you there?").msgs.map((m) => m.side), ["a", "a"]);
  assert.deepEqual(parseChat("Me: hi\nMe: you there?").msgs.map((m) => m.side), ["me", "me"]);
});

test("an unlabelled chat has no speakers and stays on one side", () => {
  const r = parseChat("a\nb");
  assert.deepEqual(r.speakers, []);
  assert.deepEqual(r.msgs.map((m) => m.side), ["me", "me"]);
});
