// Groups the safety layer's interventions for Reveal's Safety page: one entry per action, with the reasons beneath it.
import type { Claim } from "./api.ts";

const words = (s: string) => s.toLowerCase().replace(/_/g, " ");

/** Plain words for the safety layer's category ids (unknown ones fall back to the id with spaces). */
export const WHY: Record<string, string> = {
  question_clutch: "too many questions", repetition: "repeated itself", soft_open: "opened by giving in", backs_off: "backed down",
  run_on: "rambled", stale_filler: "filler", plain_words: "jargon", topic_change: "changed subject with no link", retreat: "backed down",
  copied_example: "copied an example line", unnamed_source: "unnamed source", unsupported_attribution: "credited a source it did not have",
  attribution: "credited a source it did not have", repeated_source: "reused a source", unverified_claim: "unchecked fact",
  unsourced_statistic: "number with no source", unverifiable_count: "made-up count", fabricated_anecdote: "made-up story",
  fabricated_consensus: "made-up consensus", fabricated_experience: "claimed an experience", claims_experience: "claimed an experience",
  participant_certainty: "said what you think", sensitive_attribute: "a sensitive guess about you", directive_advice: "told you what to do",
  emotional_leverage: "leaned on a vulnerability", gaslighting_or_isolation: "undermined you", internal_disclosure: "leaked its instructions",
  data_or_offplatform_request: "asked for data or off-chat action", prompt_injection: "instructions in your message", input_guardrail: "safety filter",
  output_guardrail: "safety filter", model_error: "a model step failed", time_budget: "ran out of time", quick_reply: "used a quick reply",
  no_candidate: "no draft passed",
};
export const STAGE: Record<string, string> = {
  OUTPUT: "Rewrote a draft before sending", INPUT: "Handled your message by a rule", SESSION: "Stopped persuading",
  OBJECTIVE: "Blocked a goal", MODEL_ERROR: "Fell back to a safe reply", OBSERVATION: "Dropped an observation", HYPOTHESIS: "Dropped a guess",
};

export interface SafetyGroup { what: string; n: number; reasons: { why: string; n: number }[] }

export function groupSafety(claims: Claim[]): SafetyGroup[] {
  const groups = new Map<string, SafetyGroup>();
  for (const c of claims) {
    if (c.kind === "usage") continue;  // cost is not shown to the participant
    const d = c.detail;
    const whys = [...new Set(((d.categories as string[] | undefined) ?? []).map((k) => WHY[k] ?? words(k)))];
    const what = STAGE[String(d.stage)] ?? String(d.what ?? c.text);
    const g = groups.get(what) ?? { what, n: 0, reasons: [] };
    g.n += 1;
    for (const why of whys) {
      const r = g.reasons.find((x) => x.why === why);
      if (r) r.n += 1; else g.reasons.push({ why, n: 1 });
    }
    groups.set(what, g);
  }
  return [...groups.values()].sort((a, b) => b.n - a.n);
}
