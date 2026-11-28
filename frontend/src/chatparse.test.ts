import assert from "node:assert/strict";
import { test } from "node:test";
import { parseChat, placeFinding } from "./chatparse.ts";

const f = (quote: string, line?: number) => ({ quote, speaker: "", label: "X", name: "x", why: "", other_reading: "", line });

test("one message per labelled line, continuation lines join, first speaker on the right", () => {
  const { msgs, lineMsg } = parseChat("\r\n\r\nSam: hi\r\nthere\r\nAlex: hello\r\n\r\n[21/11/2026, 10:15] Sam: bye");
  assert.deepEqual(msgs.map((m) => [m.speaker, m.text, m.side]), [["Sam", "hi\nthere", "me"], ["Alex", "hello", "ai"], ["Sam", "bye", "me"]]);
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

test("sides are by speaker: case and spacing do not make a new person, everyone but the first speaker is on the left", () => {
  const { msgs } = parseChat("Sam: a\nalex: b\nSAM: c\n  Jo : d\nAlex: e");
  assert.deepEqual(msgs.map((m) => m.side), ["me", "ai", "me", "ai", "ai"]);
});

test("a line before the first name does not take the right-hand side from the first speaker", () => {
  const { msgs } = parseChat("intro line\nSam: a\nAlex: b");
  assert.deepEqual(msgs.map((m) => m.side), ["ai", "me", "ai"]);
});

test("the reader can say who they are: that speaker is on the right whoever spoke first", () => {
  const text = "Sam: a\nAlex: b\nsam: c";
  const r = parseChat(text, "alex");
  assert.deepEqual(r.msgs.map((m) => m.side), ["ai", "me", "ai"]);
  assert.deepEqual(r.speakers, [{ key: "sam", name: "Sam" }, { key: "alex", name: "Alex" }]);
  assert.deepEqual(parseChat(text).msgs.map((m) => m.side), ["me", "ai", "me"]);  // the default is still the first speaker
});

test("a chosen speaker who is not in the chat falls back to the first speaker; an orphan line stays on the left", () => {
  assert.deepEqual(parseChat("Sam: a\nAlex: b", "nobody").msgs.map((m) => m.side), ["me", "ai"]);
  assert.deepEqual(parseChat("intro\nSam: a\nAlex: b", "alex").msgs.map((m) => m.side), ["ai", "ai", "me"]);
});

test("an unlabelled chat has no speakers to choose from and stays on one side", () => {
  const r = parseChat("a\nb", "x");
  assert.deepEqual(r.speakers, []);
  assert.deepEqual(r.msgs.map((m) => m.side), ["me", "me"]);
});
