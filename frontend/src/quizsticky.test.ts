import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

// A long card pushed the answer chips below the fold. The quiz's interactive group is pinned like Replay's .rewind-bar.
test("Study's quiz controls are sticky with an opaque background", () => {
  const css = readFileSync(new URL("./styles.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  const rule = css.split("}").find((r) => /\.quiz-controls\s*\{/.test(r));
  assert.ok(rule, "no .quiz-controls rule");
  assert.match(rule, /position:\s*sticky/);
  assert.match(rule, /bottom:\s*0/);
  assert.match(rule, /background:\s*var\(--bg\)/);
});

test("practice() renders the timer, chips, switch and verdict inside .quiz-controls", () => {
  const ts = readFileSync(new URL("./study.ts", import.meta.url), "utf8");
  assert.match(ts, /class: "quiz-controls" \}, timerBar\(\), row, sw, note\)/);
});
