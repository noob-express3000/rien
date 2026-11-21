// The colour themes (owner, 2026-11-18: you are neutral, friendly and unassuming; Rien is always dark and aggressive).
//
// To add a theme, add ONE line below: an id, a name, and your colour as a six-digit hex. Nothing else changes: the picker lists it,
// the choice is remembered, and `backend/tests/test_theme.py` reads this file and fails if the colour does not meet the contrast
// the interface needs (text on your bubbles, your colour on the dark room, the primary button). A theme changes only YOUR colour, so
// the interface stays at five colours and Rien's red is never touched. Keep it soft: pale, low in saturation, nothing that reads as
// an alarm.
export interface Theme { id: string; name: string; me: string }

export const THEMES: readonly Theme[] = [
  { id: "fog", name: "Fog", me: "#a9bccb" },    // the default (the same value as --me in styles.css)
  { id: "sand", name: "Sand", me: "#d4c4a6" },
  { id: "sage", name: "Sage", me: "#b3c5a9" },
  { id: "lilac", name: "Lilac", me: "#c3b6e6" },
  { id: "sea", name: "Sea", me: "#8fd6cc" },
  { id: "sky", name: "Sky", me: "#8fc1f2" },
];

export const DEFAULT_THEME = THEMES[0];
