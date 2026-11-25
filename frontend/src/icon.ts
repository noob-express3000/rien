// UI icons, drawn as SVG: the retro font has no symbol glyphs (they render as empty boxes). Fixed path data only, built with
// createElementNS, never from markup strings. Every icon is decorative (aria-hidden): the button that holds it carries the label.

const NS = "http://www.w3.org/2000/svg";
type Part = [tag: string, attrs: Record<string, string>];
const p = (d: string, extra: Record<string, string> = {}): Part => ["path", { d, ...extra }];
const c = (cx: number, cy: number, r: number, extra: Record<string, string> = {}): Part =>
  ["circle", { cx: String(cx), cy: String(cy), r: String(r), ...extra }];
const solid = { fill: "currentColor", stroke: "none" };

const ICONS = {
  menu: [p("M4 7h16M4 12h16M4 17h10")],
  close: [p("M6 6l12 12M18 6 6 18")],
  send: [p("M5 12h13M13 6l6 6-6 6")],
  chat: [p("M4 5h16v11H10l-6 4z")],
  training: [c(12, 12, 9), c(12, 12, 5), c(12, 12, 1.2, solid)],
  analyse: [c(10.5, 10.5, 6.5), p("M15.5 15.5 21 21"), p("M8 10.5h5")],
  intel: [p("M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"), c(12, 12, 3)],
  sound: [p("M4 9.5h3.5L13 5v14l-5.5-4.5H4z"), p("M16.5 9a4 4 0 0 1 0 6M19 6.5a7.5 7.5 0 0 1 0 11")],
  mute: [p("M4 9.5h3.5L13 5v14l-5.5-4.5H4z"), p("M16.5 9.5l5 5M21.5 9.5l-5 5")],
  motion: [p("M3 12c2.5-5 5.5-5 8 0s5.5 5 8 0"), p("M3 17c2.5-5 5.5-5 8 0s5.5 5 8 0", { opacity: "0.5" })],
  still: [p("M3 12h18"), p("M3 17h18", { opacity: "0.5" })],
  theme: [c(12, 12, 9), p("M12 3a9 9 0 0 1 0 18z", solid)],
  keys: [c(12, 12, 9), p("M9.5 9.5a2.5 2.5 0 1 1 3.4 2.3c-.6.3-.9.8-.9 1.5v.4"), c(12, 16.6, 0.9, solid)],
  lock: [p("M5.5 11h13v9h-13z"), p("M8.5 11V8a3.5 3.5 0 0 1 7 0v3")],
  again: [p("M4.5 12a7.5 7.5 0 1 0 2.3-5.4"), p("M4.5 4.5v4h4")],
  play: [p("M8 5v14l11-7z", solid)],
  pause: [p("M8 5v14M16 5v14", { "stroke-width": "3" })],
  step: [p("M6 5v14l9-7z", solid), p("M18 5v14", { "stroke-width": "2.5" })],
  skip: [p("M3.5 5v14l8.5-7z", solid), p("M12 5v14l8.5-7z", solid)],
  flag: [p("M6 21V4"), p("M6 4.5h11l-2.2 4 2.2 4H6", solid)],
  left: [p("M20 12H5M11.5 5.5 5 12l6.5 6.5")],
  right: [p("M4 12h15M12.5 5.5 19 12l-6.5 6.5")],
  plus: [p("M12 5v14M5 12h14")],
} satisfies Record<string, Part[]>;
export type IconName = keyof typeof ICONS;

export function icon(name: IconName, cls = ""): SVGSVGElement {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", `icon ${cls}`.trim());
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "2");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  for (const [tag, attrs] of ICONS[name] as Part[]) {
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    svg.append(node);
  }
  return svg;
}
