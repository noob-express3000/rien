import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const ts = readFileSync(new URL("./study.ts", import.meta.url), "utf8");
const css = readFileSync(new URL("./styles.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
const rule = (sel: RegExp) => css.split("}").find((r) => sel.test(r));

test("Lessons groups are <details> that start closed unless opened this visit (owner, 2026-12-01)", () => {
  assert.match(ts, /el\("details", \{ class: "lessons", open: openedGroups\.has\(g\)/);
  assert.match(ts, /el\("summary", \{ class: "grp" \}, g\)/);
  assert.match(ts, /const openedGroups = new Set<string>\(\)/);
});

test("a lesson row is a card at rest, lighter on hover", () => {
  const r = rule(/^\s*\.lesson-row\s*\{/m);
  assert.ok(r, "no .lesson-row rule");
  assert.match(r, /background:\s*var\(--surface\)/);
  assert.match(r, /border-radius:\s*var\(--r-sm\)/);
  assert.match(rule(/\.lesson-row:hover/)!, /background:\s*var\(--surface-2\)/);
});
