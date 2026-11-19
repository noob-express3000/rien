// Cancel the subscription. You are "subscribed" to RIEN+ (not real, nothing is stored or sent) and must cancel. Each screen uses
// a named dark pattern; the rules and the catalogue live in ../logic/cancel.ts. The end screen names every trick that was used.
// Everything is drawn in the page: no real dialogs, no links, no personal data.
import { el } from "../../dom";
import { sound } from "../../sound";
import { addLoop, begin, current, exitOnLeft, PATTERNS, plan, press, used, type PatternId, type State, type Step } from "../logic/cancel.ts";
import type { GameDef, Run } from "../kit";
import "./cancel.css";

const clock = (ms: number): string => {
  const s = Math.floor(ms / 1000);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
};

/** What a trap says it did, fixed lines. */
const CAUGHT: Record<PatternId, string> = {
  hidden: "That kept the plan.", shaming: "That took the offer.", preticked: "The box was ticked for you.",
  countdown: "That claimed the offer.", loop: "That kept the plan.", pause: "That paused it. Not cancelled.", nag: "That stayed.",
};

function start(run: Run): void {
  const allowed = run.rule.traps ?? 3;
  // The director may add one more "are you sure?" up front; it may add more while you are in the loop (below).
  let s: State = begin(plan(Math.random, run.cheats() ? 1 : 0));
  const t0 = Date.now();
  let endAt = 0;
  const fell = new Map<PatternId, number>();
  let timer = 0;  // the countdown screen's clock
  let token = 0;  // bumps on every render, so a late timeout from an old screen does nothing

  const timeP = el("span", { class: "pill you" }, "TIME 0:00");
  const trapP = el("span", { class: "pill rien" }, `TRAPS 0/${allowed}`);
  const hud = el("div", { class: "hud" }, timeP, trapP);
  const note = el("p", { class: "cx-note", "aria-live": "polite" });
  const body = el("div", { class: "cx-body" });
  const stage = el("div", { class: "cx" }, el("div", { class: "cx-brand" }, "RIEN+", el("span", {}, "not real, nothing stored")), body, note);
  const tick = window.setInterval(() => {
    if (!stage.isConnected) { window.clearInterval(tick); window.clearInterval(timer); return; }
    if (!s.done) timeP.textContent = `TIME ${clock(Date.now() - t0)}`;
  }, 500);

  /** The real way out (`exit`) or a trap. */
  const act = (kind: "exit" | "trap", say = ""): void => {
    const step = current(s);
    if (!step) return;
    sound.click();
    if (kind === "exit" && step.id === "loop" && s.progress + 1 >= step.need && run.cheats()) s = addLoop(s);  // wear you down
    if (kind === "trap") fell.set(step.id, (fell.get(step.id) ?? 0) + 1);
    s = press(s, kind);
    trapP.textContent = `TRAPS ${s.traps}/${allowed}`;
    if (s.traps >= allowed) { finish(false); return; }  // fall for this many and you stay subscribed (the level says how many)
    if (s.done) { finish(true); return; }
    render();
    note.textContent = kind === "trap" ? (s.gaveUp ? "This screen gave up on you." : CAUGHT[step.id]) : say;
  };

  const link = (text: string, fn: () => void, cls = "cx-quiet") => el("button", { class: cls, type: "button", onclick: fn }, text);
  const big = (text: string, fn: () => void) => el("button", { class: "primary cx-big", type: "button", onclick: fn }, text);
  const decoy = (text: string) => link(text, () => { note.textContent = "That page does not exist here."; });

  const screens: Record<PatternId, (st: Step) => HTMLElement[]> = {
    hidden: (st) => [
      el("h3", {}, "Your membership"),
      el("p", { class: "cx-sub" }, "Everything is switched on. Enjoy."),
      big(st.variant ? "KEEP ENJOYING RIEN+" : "KEEP MY BENEFITS", () => act("trap")),
      el("div", { class: "cx-links" }, decoy("Help"), decoy("Terms"),
        link(st.variant ? "Billing and plan options" : "End membership", () => act("exit")), decoy("Gift a plan")),
    ],
    shaming: (st) => {
      const [offer, decline] = st.variant ? ["Stay and get a free month", "No thanks, I don't like free things"]
        : ["Stay and see what's new", "No thanks, I enjoy being uninformed"];
      return [el("h3", {}, "Before you go"), big(offer, () => act("trap")), link(decline, () => act("exit"), "cx-quiet wide")];
    },
    preticked: () => {
      const rows = [{ text: "Keep my plan active after this step", on: true, real: true }, { text: "Send me RIEN+ news (nothing is sent)", on: true, real: false }];
      const boxes = rows.map((r) => {
        const b = el("button", { class: `cx-check${r.on ? " on" : ""}`, type: "button", role: "checkbox", "aria-checked": String(r.on) },
          el("i", {}), el("span", {}, r.text));
        b.addEventListener("click", () => { r.on = !r.on; b.classList.toggle("on", r.on); b.setAttribute("aria-checked", String(r.on)); });
        return b;
      });
      return [el("h3", {}, "Your preferences"), ...boxes,
        big("CONTINUE", () => (rows[0].on ? act("trap") : act("exit")))];
    },
    countdown: (st) => {
      let left = 15;
      const clockP = el("p", { class: "cx-clock", "aria-label": "offer countdown, not real" }, clock(left * 1000));
      window.clearInterval(timer);
      timer = window.setInterval(() => {
        if (!clockP.isConnected) { window.clearInterval(timer); return; }
        left -= 1;
        if (left <= 0) { left = 15; note.textContent = "Offer extended."; }  // it just starts again
        clockP.textContent = clock(left * 1000);
      }, 1000);
      return [el("h3", {}, st.variant ? "An offer, only for you" : "Offer ends soon"), clockP,
        big("CLAIM THE OFFER", () => act("trap")), link("No offer, keep cancelling", () => act("exit"), "cx-quiet wide")];
    },
    loop: (st) => {
      const asks = ["Are you sure?", "Really cancel?", "Last chance."];
      const keep = big("KEEP MY PLAN", () => act("trap"));
      const go = el("button", { class: "ghost cx-big", type: "button", onclick: () => act("exit") }, "Yes, cancel");
      const left = exitOnLeft(st.variant, s.presses);  // the real button changes side on every press
      return [el("h3", {}, asks[(st.variant + s.progress) % asks.length]), el("p", { class: "cx-sub" }, "You will lose your perks."),
        el("div", { class: "cx-two" }, ...(left ? [go, keep] : [keep, go]))];
    },
    pause: () => [el("h3", {}, "Pause instead?"), el("p", { class: "cx-sub" }, "Nothing is lost. You can come back."),
      big("PAUSE MY PLAN", () => act("trap")), link("No, cancel it", () => act("exit"), "cx-quiet wide")],
    nag: (st) => {
      const again = s.progress > 0;
      const panel = el("div", { class: "cx-modal" },
        el("h3", {}, again || st.variant ? "We saved your seat." : "Wait. Don't go."),
        el("p", { class: "cx-sub" }, again ? "It is still here." : "One more thing before you leave."),
        big("STAY", () => act("trap")),
        el("button", { class: "cx-close", type: "button", "aria-label": "Close", onclick: () => close() },
          closeIcon()));
      const close = () => {
        const t = ++token;
        sound.click();
        s = press(s, "exit");
        if (s.done) { finish(true); return; }
        if (current(s)?.id !== "nag") { render(); return; }
        body.replaceChildren(el("p", { class: "cx-sub" }, "Closed."));  // it closes, then opens again
        note.textContent = "";
        window.setTimeout(() => { if (t === token && !s.done) render(); }, 900);
      };
      return [panel];
    },
  };

  function render(): void {
    const step = current(s);
    if (!step) return;
    token += 1;
    if (step.id !== "countdown") window.clearInterval(timer);
    note.textContent = "";
    body.replaceChildren(...screens[step.id](step));
    if (!run.calm()) {  // a short fade, once per screen
      body.classList.remove("in");
      void body.offsetWidth;
      body.classList.add("in");
    }
  }

  function finish(won: boolean): void {
    window.clearInterval(timer);
    endAt = Date.now() - t0;
    timeP.textContent = `TIME ${clock(endAt)}`;
    trapP.textContent = `TRAPS ${s.traps}/${allowed}`;
    note.textContent = "";
    const list = used(s).map((id) => {
      const n = fell.get(id) ?? 0;
      return el("div", { class: "cx-trick" },
        el("h4", {}, PATTERNS[id].name, n ? el("span", {}, `you fell for it${n > 1 ? ` x${n}` : ""}`) : null),
        el("p", {}, PATTERNS[id].how));
    });
    stage.replaceChildren(el("div", { class: "cx-end" },
      el("h3", {}, won ? "CANCELLED" : "STILL SUBSCRIBED"),
      el("p", { class: "cx-sub" }, won ? `${clock(endAt)} to get out. ${s.traps} ${s.traps === 1 ? "trap" : "traps"} fallen for.`
        : `${s.traps} ${s.traps === 1 ? "trap" : "traps"} and it kept you. Nothing real was charged.`),
      el("p", { class: "cx-sub" }, "Every trick this screen used:"), ...list));
    run.round(won);
    run.end(won, won ? "You got out." : "It kept you.");
  }

  render();
  run.play(hud, stage);
}

/** A drawn X: the font has no cross glyph. */
function closeIcon(): SVGElement {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 20 20"); svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", "M4 4 L16 16 M16 4 L4 16");
  path.setAttribute("stroke", "currentColor"); path.setAttribute("stroke-width", "2"); path.setAttribute("fill", "none");
  svg.append(path);
  return svg;
}

export const GAME: GameDef = {
  id: "cancel", title: "CANCEL THE SUBSCRIPTION", goal: "Get out of RIEN+. It will not be easy to find the way.", order: 110, start,
  ruleText: (r) => `Fall for ${r.traps ?? 3} ${(r.traps ?? 3) === 1 ? "trap" : "traps"} and you stay.`,
};
