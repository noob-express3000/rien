// Plain-language tactic names. Keys must match backend Tactic values
// (backend/tests/test_reveal_experience.py checks every guessable tactic is listed here, and
// backend/tests/test_tactic_parity.py that this is exactly the set Rien can use). It is the Study quiz's option pool,
// the flag picker's list and the fine-print list, so it must hold only techniques Rien itself may use. MINIMIZATION and
// FALSE_BINARY are Analyse labels Rien does not do, so they stay out.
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
  DISARMING_HUMOR: "disarming humor",
  INSTRUMENTAL_VALIDATION: "validation as a lead-in",
  HEDGING: "hedging",
};

/** A readable name for any tactic value; never the word "unknown" (a missing one is just a plain reply). */
export const tacticName = (t: string | null | undefined): string =>
  (t && TACTIC_NAMES[t]) || (t === "SAFE_FALLBACK" ? "a neutral reply" : t ? t.toLowerCase().replace(/_/g, " ") : "a plain reply");
