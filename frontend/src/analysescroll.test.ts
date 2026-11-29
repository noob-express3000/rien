import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

// Analyse's conversation scrolled with jitter when its bubbles used content-visibility: each off-screen bubble was a guessed height
// until it was measured, so the scroll height changed once per bubble while scrolling (measured: 1,419 changes in a 1,500-message chat).
test("Analyse's conversation bubbles are not skipped or sized by a guess while scrolling", () => {
  const css = readFileSync(new URL("./styles.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
  const rules = css.split("}").filter((r) => r.includes(".an-convo"));
  assert.ok(rules.length > 0);
  for (const r of rules) assert.doesNotMatch(r, /content-visibility|contain-intrinsic-size/, r.trim());
});
