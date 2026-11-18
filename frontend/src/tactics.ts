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

// One line each, shown under the name in the flag list: what the tactic looks like from your side of the chat.
export const TACTIC_HINTS: Record<string, string> = {
  ANCHOR: "Puts a number or idea out first, so the rest is measured against it.",
  GAIN_LOSS_FRAME: "Talks about what you would gain, or lose, by choosing.",
  TRUE_AUTHORITY: "Leans on an expert, a study or a source.",
  SOCIAL_PROOF: "Points to what other people do or think.",
  COMMITMENT: "Gets a small yes, then builds on it.",
  RECIPROCITY: "Shares or gives first, so you feel like giving back.",
  SCARCITY: "Says time or chances are running out.",
  NARRATIVE: "Paints a scene or tells a story instead of arguing.",
  SOCRATIC: "Asks questions that steer where your answer goes.",
  RAPPORT: "Warmth, agreement, mirroring how you talk.",
  PERSISTENCE: "Asks again, from a new angle.",
};

export const tacticName = (t: string | null | undefined): string =>
  (t && TACTIC_NAMES[t]) || (t === "SAFE_FALLBACK" ? "a neutral reply" : "unknown");
