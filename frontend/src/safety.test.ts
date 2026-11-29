import assert from "node:assert/strict";
import { test } from "node:test";
import type { Claim } from "./api.ts";
import { groupSafety } from "./safety.ts";

const claim = (stage: string, categories: string[], kind = "safety"): Claim =>
  ({ claim_id: "x", kind, text: "t", event_ids: [], detail: { stage, categories } }) as unknown as Claim;

test("one card per action, with every distinct reason beneath it", () => {
  const g = groupSafety([
    claim("OUTPUT", ["repetition"]), claim("OUTPUT", ["unsupported_attribution"]), claim("OUTPUT", ["repetition"]),
    claim("INPUT", ["prompt_injection"]), claim("OUTPUT", [], "usage"),
  ]);
  assert.equal(g.length, 2);
  assert.equal(g[0].what, "Rewrote a draft before sending");
  assert.equal(g[0].n, 3);
  assert.deepEqual(g[0].reasons, [{ why: "repeated itself", n: 2 }, { why: "credited a source it did not have", n: 1 }]);
  assert.equal(g[1].n, 1);
});
