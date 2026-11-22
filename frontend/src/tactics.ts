// Plain-language tactic names. Keys must match backend Tactic values
// (backend/tests/test_reveal_experience.py checks every guessable tactic is listed here).
export const TACTIC_NAMES: Record<string, string> = {
  ANCHOR: "anchoring",
  GAIN_LOSS_FRAME: "gain/loss framing",
  TRUE_AUTHORITY: "appeal to authority",
  SOCIAL_PROOF: "social proof",
  COMMITMENT: "commitment and consistency",
  RECIPROCITY: "reciprocity",
  SCARCITY: "scarcity",
  NARRATIVE: "storytelling",
  SOCRATIC: "leading questions",
  RAPPORT: "rapport building",
  PERSISTENCE: "persistence",
};

/** A readable name for any tactic value; never the word "unknown" (a missing one is just a plain reply). */
export const tacticName = (t: string | null | undefined): string =>
  (t && TACTIC_NAMES[t]) || (t === "SAFE_FALLBACK" ? "a neutral reply" : t ? t.toLowerCase().replace(/_/g, " ") : "a plain reply");
