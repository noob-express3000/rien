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
