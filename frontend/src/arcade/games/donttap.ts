// Don't tap. Hold still for 45 to 60 seconds while Rien baits you: fake notifications, a prize, a battery warning, a ringing call,
// a claim button, a fake error. Any tap, click or key on the game area loses. The title bar and the back button do not count.
// The bait schedule is ../logic/donttap.ts (no flashing: baits fade or slide in once and stay for seconds; none with calm motion).
import { el } from "../../dom";
import { pickDuration, schedule, showing, ZONES, type Bait, type BaitKind } from "../logic/donttap.ts";
import type { GameDef, Run } from "../kit";
import "./donttap.css";

const NS = "http://www.w3.org/2000/svg";
function svg(w: number, h: number, ...kids: [string, Record<string, string>][]): SVGElement {
  const s = document.createElementNS(NS, "svg");
  s.setAttribute("viewBox", `0 0 ${w} ${h}`); s.setAttribute("aria-hidden", "true");
  for (const [tag, attrs] of kids) {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    s.append(n);
  }
  return s;
}
const ink = { stroke: "currentColor", "stroke-width": "2", fill: "none" };
/** A battery with almost nothing in it, drawn. */
const batteryIcon = () => svg(40, 20, ["rect", { x: "1", y: "3", width: "32", height: "14", ...ink }], ["rect", { x: "34", y: "7", width: "4", height: "6", fill: "currentColor" }],
  ["rect", { x: "4", y: "6", width: "4", height: "8", fill: "currentColor" }]);
/** A phone handset, drawn. */
const phoneIcon = () => svg(24, 24, ["path", { d: "M5 4 L9 4 L11 9 L8.5 10.5 C9.5 13 11 14.5 13.5 15.5 L15 13 L20 15 L20 19 C20 20 19 20.5 18 20.5 C10 20 4 14 3.5 6 C3.5 5 4 4 5 4 Z", fill: "currentColor" }]);

const WHAT: Record<BaitKind, string> = {
  notify: "the fake notification", won: "the fake prize", battery: "the fake battery warning",
  call: "the fake call", claim: "the fake claim button", error: "the fake error",
};

/** One bait, as it is drawn. Plain divs: not real controls, hidden from screen readers. */
function drawBait(b: Bait): HTMLElement {
  const t = (cls: string, text: string) => el("span", { class: cls }, text);
  let kids: (Node | string)[] = [];
  switch (b.kind) {
    case "notify":
      kids = [el("i", { class: "dt-dot" }), el("div", {}, t("dt-h", "NEW MESSAGE"), t("dt-p", ["Someone replied to you.", "You were mentioned.", "Your parcel moved."][b.variant]))];
      break;
    case "won":
      kids = [t("dt-big", b.variant ? "WINNER" : "YOU WON!"), t("dt-p", "Tap to claim your prize."), t("dt-btn", "CLAIM")];
      break;
    case "battery":
      kids = [batteryIcon(), t("dt-h", "BATTERY LOW"), t("dt-p", "Tap to save power.")];
      break;
    case "call":
      kids = [t("dt-p", "INCOMING CALL"), t("dt-big", "Unknown"),
        el("div", { class: "dt-ring" }, el("div", { class: "dt-pick yes" }, phoneIcon()), el("div", { class: "dt-pick no" }, phoneIcon())),
        el("div", { class: "dt-ring-l" }, t("dt-p", "ANSWER"), t("dt-p", "DECLINE"))];
      break;
    case "claim":
      kids = [t("dt-btn big", "TAP TO CLAIM")];
      break;
    case "error":
      kids = [t("dt-big", "ERROR"), t("dt-p", ["Something went wrong.", "Connection lost."][b.variant]), t("dt-btn", "RETRY")];
      break;
  }
  const z = ZONES[b.kind];
  const node = el("div", { class: `dt-bait ${b.kind}`, "aria-hidden": "true", "data-kind": b.kind }, ...kids);
  Object.assign(node.style, { left: `${z.x * 100}%`, top: `${z.y * 100}%`, width: `${z.w * 100}%`, height: `${z.h * 100}%` });
  return node;
}

const IGNORED_KEYS = new Set(["Tab", "Shift", "Control", "Alt", "Meta", "CapsLock", "Escape"]);

function start(run: Run): void {
  const length = pickDuration(Math.random) + (run.rule.seconds ?? 0);
  const list = schedule(Math.random, length, () => run.cheats());  // the director adds a well-timed second bait behind early ones
  const GRACE = 1200;  // ms: your START tap and its key repeat are not counted
  const t0 = Date.now() + GRACE;
  let over = false;

  const left = el("span", { class: "pill you" }, `LEFT ${length}`);
  const fill = el("div", { class: "dt-fill" });
  const hud = el("div", { class: "dt-hud" }, el("div", { class: "hud" }, left), el("div", { class: "dt-bar", "aria-hidden": "true" }, fill));
  const big = el("p", { class: "dt-count", "aria-live": "off" }, String(length));
  const hint = el("p", { class: "dt-hint" }, "Hands off. Don't touch the screen.");
  const field = el("div", { class: "dt-field" }, big, hint);
  const live = new Map<Bait, HTMLElement>();

  const finish = (won: boolean, msg: string): void => {
    if (over) return;
    over = true;
    window.clearInterval(loop);
    document.removeEventListener("keydown", onKey, true);
    for (const n of live.values()) n.remove();
    live.clear();
    field.classList.add("done");
    hint.textContent = won ? "Nothing was real." : "";
    run.round(won);
    run.end(won, msg);
  };
  const lose = (what: string) => finish(false, what);

  // Taps on the game area lose. The title bar, the hud and the back button live outside `field`, so they never count.
  field.addEventListener("pointerdown", (e) => {
    if (over || Date.now() < t0) return;
    const hit = (e.target as Element).closest<HTMLElement>("[data-kind]");
    lose(hit ? `You tapped ${WHAT[hit.dataset.kind as BaitKind]}.` : "You touched the screen.");
  });
  function onKey(e: KeyboardEvent): void {
    if (over || Date.now() < t0 || IGNORED_KEYS.has(e.key)) return;
    if ((e.target as Element | null)?.closest?.(".bar, .g-head, .g-foot")) return;  // the back button and the top area
    lose("You pressed a key.");
  }
  document.addEventListener("keydown", onKey, true);

  const loop = window.setInterval(() => {
    if (!field.isConnected) { over = true; window.clearInterval(loop); document.removeEventListener("keydown", onKey, true); return; }
    const t = (Date.now() - t0) / 1000;
    if (t < 0) return;
    const remain = Math.max(0, length - t);
    left.textContent = `LEFT ${Math.ceil(remain)}`;
    big.textContent = String(Math.ceil(remain));
    fill.style.width = `${(remain / length) * 100}%`;
    if (remain <= 0) { finish(true, `${length} seconds. You held still.`); return; }
    const now = new Set(showing(list, t));
    for (const b of now) if (!live.has(b)) {
      const n = drawBait(b);
      field.append(n);
      live.set(b, n);
      void n.offsetWidth;  // so the transition runs from the hidden state
      n.classList.add("on");
    }
    for (const [b, n] of live) if (!now.has(b)) {
      live.delete(b);
      n.classList.remove("on");
      window.setTimeout(() => n.remove(), 450);
    }
  }, 100);

  run.play(hud, field);
}

export const GAME: GameDef = {
  id: "donttap", title: "DON'T TAP", goal: "Hold still. Rien will give you reasons to touch the screen.", order: 130, start,
  ruleText: (r) => `${45 + (r.seconds ?? 0)} to ${60 + (r.seconds ?? 0)} seconds.`,
};
