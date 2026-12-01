// The colour themes. Each theme is a full five-colour palette: bg, text, dim, me (your colour) and rien (Rien's colour).
//
// The owner's rule changed. 2026-11-18: "you are neutral, friendly and unassuming; Rien is always dark and aggressive". That held
// while Rien was a fixed red and a theme only changed `me`. In this session the owner decided: "We cannot guarantee red will
// always stand out". So a theme now sets all five colours, and Rien's colour is COMPUTED per theme by compute_rien() in
// scripts/palettes.py: red when red works on that room, another hue when it does not (a red room, a pink `me`).
//
// To add a theme, add ONE line below. Do not pick `rien` by hand: run
//     python scripts/palettes.py --emit ID NAME BG TEXT DIM ME
// and paste the line it prints. `backend/tests/test_theme.py` reads this file and fails if any theme misses a contrast pair, if
// `rien` is not what compute_rien() returns, if Rien is not clearly distinct from `me`, text and dim, or if Rien is not the most
// vivid colour. Keep `me` soft (pale, below the saturation of Rien); keep the room dark.
// The intro screen and the EULA screen follow the picked theme too (owner, 2026-12-01: "making the themes universal is
// better"); they used to be exempt and render in the default look only, but styles.css no longer shadows the tokens
// on them. See frame.ts's theme-application comment for the fuller note.
export interface Theme { id: string; name: string; bg: string; text: string; dim: string; me: string; rien: string }

export const THEMES: readonly Theme[] = [
  { id: "fog", name: "Fog", bg: "#0c0c0d", text: "#ebe7e0", dim: "#9a9893", me: "#a9bccb", rien: "#ef4c52" },    // the default (the same five values as :root in styles.css)
  { id: "sand", name: "Sand", bg: "#100e0b", text: "#efe8da", dim: "#a39b8c", me: "#d4c4a6", rien: "#ef4a8f" },
  { id: "sage", name: "Sage", bg: "#0b0e0b", text: "#e4eadf", dim: "#96a08f", me: "#b3c5a9", rien: "#ef4f55" },
  { id: "lilac", name: "Lilac", bg: "#0e0c12", text: "#e9e6f0", dim: "#9d98ab", me: "#c3b6e6", rien: "#ef4f55" },
  { id: "sea", name: "Sea", bg: "#090e0e", text: "#dfecea", dim: "#8fa3a0", me: "#8fd6cc", rien: "#ef4f55" },
  { id: "sky", name: "Sky", bg: "#090c12", text: "#e1e8f2", dim: "#94a0b3", me: "#8fc1f2", rien: "#ef4c52" },
  { id: "ember", name: "Ember", bg: "#120c08", text: "#f0e4d6", dim: "#a8967f", me: "#e8a25c", rien: "#ef4a8f" },
  { id: "rose", name: "Rose", bg: "#120b0e", text: "#f0e3e7", dim: "#a8929a", me: "#e7a3b8", rien: "#efd34a" },
  { id: "midnight", name: "Midnight", bg: "#05070f", text: "#dde4f5", dim: "#8793b0", me: "#86a3e8", rien: "#ef4a50" },
  { id: "oxblood", name: "Oxblood", bg: "#170a0b", text: "#f0e2dd", dim: "#b4978f", me: "#d9b8a0", rien: "#ef4ae1" },
  { id: "plum", name: "Plum", bg: "#100b13", text: "#efe4f1", dim: "#a590aa", me: "#d7a6e0", rien: "#ef4f55" },
  { id: "moss", name: "Moss", bg: "#080d09", text: "#e2ebdd", dim: "#8fa192", me: "#a8d08d", rien: "#ef4c52" },
  { id: "mono", name: "Mono", bg: "#0a0a0a", text: "#f0f0f0", dim: "#999999", me: "#cfcfcf", rien: "#ef4a50" },
  { id: "dusk", name: "Dusk", bg: "#0d0b14", text: "#e6e3f0", dim: "#9a96ab", me: "#a7a3e0", rien: "#ef4a50" },
  { id: "forest", name: "Forest", bg: "#080c0a", text: "#dfe9e3", dim: "#8da398", me: "#8fc9a6", rien: "#ef4a50" },
  { id: "slate", name: "Slate", bg: "#0b0d10", text: "#e3e7ec", dim: "#939aa5", me: "#9fb0c4", rien: "#ef4f55" },
  { id: "copper", name: "Copper", bg: "#110d0a", text: "#efe3d8", dim: "#a8978a", me: "#d9a07a", rien: "#ef4ae1" },
  { id: "ink", name: "Ink", bg: "#07090c", text: "#e0e6ea", dim: "#8c98a2", me: "#7fc4d8", rien: "#ef4a50" },
];

export const DEFAULT_THEME = THEMES[0];
