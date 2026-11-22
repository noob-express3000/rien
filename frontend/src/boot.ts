// First load of a browser session: a short boot sequence, then (if the owner supplied one) the Dr. Nefarious intro.
// Browsers allow sound only after a tap or a key press, so the intro starts from one: the press that skips the boot text, or, if
// there was none, a "press any key" that the boot screen ends on. Both play once per session; neither plays under reduced motion.
import { api } from "./api";
import { el } from "./dom";
import { sleep } from "./frame";
import { sound } from "./sound";

const BOOTED = "rien.booted";
const INTRO = "rien.intro";
const LINES = [
  "RIEN OS v1.0", "MEM CHECK ............. 64K OK", "LINK ................. eu-north-1", "RETENTION ............ short",
  "LOADING CONSCIENCE ..... FAILED", "CONTINUING ANYWAY", "",
];

const reducedMotion = (): boolean =>
  document.documentElement.classList.contains("reduce-motion") || (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false);
const touch = (): boolean => window.matchMedia?.("(pointer: coarse)").matches ?? false;

function overlayWith(child: HTMLElement): HTMLElement {
  const o = el("div", { class: "overlay boot-overlay" }, child);
  document.body.append(o);
  return o;
}

/** Is there an intro to play this session? Asked while the boot text types, so the answer is ready before anyone presses. */
async function introWanted(): Promise<boolean> {
  if (sessionStorage.getItem(INTRO) || reducedMotion()) return false;
  try {
    const info = await api.intro();
    return info.available && info.bytes <= 3_000_000;
  } catch { return false; }
}

/** Plays /intro.mp4. Call it from inside a tap or key press: that is what lets the browser play the sound. If the browser still
 *  refuses sound, it plays muted with a SOUND ON button instead of being skipped. Resolves when it ends or is skipped. */
function playIntro(): Promise<void> {
  sessionStorage.setItem(INTRO, "1");
  // Full screen on the page background, the whole frame shown (the red CRT sits at the right edge; a phone crop would lose it).
  const video = el("video", { src: "/intro.mp4", playsinline: true, preload: "auto" }) as HTMLVideoElement;
  video.muted = sound.muted();
  const skip = el("button", { class: "ghost skip", type: "button" }, "SKIP");
  const unmute = el("button", { class: "ghost intro-sound", type: "button", hidden: true }, "SOUND ON");
  const overlay = el("div", { class: "intro-screen", role: "dialog", "aria-label": "Intro" }, video, unmute, skip);
  document.body.append(overlay);
  return new Promise<void>((resolve) => {
    let finished = false;
    const done = () => { if (finished) return; finished = true; video.pause(); overlay.remove(); document.removeEventListener("keydown", onKey); resolve(); };
    const onKey = (ev: KeyboardEvent) => { if (ev.key === "Escape") done(); };
    document.addEventListener("keydown", onKey);
    video.addEventListener("ended", done);
    video.addEventListener("error", done);
    skip.addEventListener("click", done);
    unmute.addEventListener("click", () => { video.muted = false; unmute.hidden = true; });
    video.play().catch(() => {
      video.muted = true;
      video.play().then(() => { if (!sound.muted()) unmute.hidden = false; }).catch(done);
    });
  });
}

let introRun: Promise<void> | null = null;

export async function bootSequence(): Promise<void> {
  const wanted = introWanted();
  let ready = false;
  let settled = false;
  let pressed = false;
  void wanted.then((v) => { ready = v; settled = true; });
  // checks that need no server: if these pass and the server has not answered yet, a press still starts the intro (a missing
  // file just closes the player at once). Waiting for the answer would play the intro outside the press, and phones then mute it.
  const likely = () => !sessionStorage.getItem(INTRO) && !reducedMotion();
  // A tab that already saw the boot (a reload) skips the typing, but if the intro has not played yet it still gets the press
  // screen: an intro started without a press is muted by the browser (found 2026-11-22: a reload during the boot did exactly that).
  const booted = !!sessionStorage.getItem(BOOTED);
  if (reducedMotion() || (booted && !likely())) { sessionStorage.setItem(BOOTED, "1"); return; }
  if (booted && !(await wanted)) return;  // a reload with no intro to play: no screen at all
  sessionStorage.setItem(BOOTED, "1");
  const pre = el("pre", { class: "boot" });
  if (booted) pre.textContent = `${LINES.join("\n")}\n`;
  const hint = el("p", { class: "k boot-hint" }, touch() ? "tap to skip" : "press any key");
  // The whole screen is one invisible button (owner, 2026-11-22: "an invisible button that blends into the background"). Every
  // browser treats a click or tap on a real button as permission to play sound; a plain div is not reliable in all of them.
  const hit = el("button", { class: "boot-hit", type: "button", "aria-label": "Begin", "data-silent": "1" });
  const overlay = overlayWith(el("div", {}, pre, hint, hit));
  hit.focus({ preventScroll: true });
  // The first press skips the typing and starts the intro right here, inside the press. A tap is listened for as "click" (the
  // finger lifting): browsers grant sound on that and on a key press, not on the finger going down.
  const press = () => {
    if (pressed) return;
    pressed = true;
    sound.unlock();
    if (!introRun && (ready || (!settled && likely()))) introRun = playIntro();
  };
  window.addEventListener("keydown", press, { once: true });
  hit.addEventListener("click", press, { once: true });
  for (const line of booted ? [] : LINES) {
    if (pressed) break;
    pre.textContent += `${line}\n`;
    sound.tick();
    await sleep(line.includes("FAILED") ? 650 : 260);
  }
  // the typing is over: the skip-press listener has done its job, so only one press can ever start the intro
  window.removeEventListener("keydown", press);
  hit.removeEventListener("click", press);
  if (!introRun && await wanted) {
    if (pressed) {
      introRun = playIntro();  // pressed before we knew: still a recent press, and the muted fallback covers a refusal
    } else {
      hint.textContent = touch() ? "TAP TO BEGIN" : "PRESS ANY KEY";
      hint.classList.add("blink");
      await new Promise<void>((resolve) => {
        const begin = () => { window.removeEventListener("keydown", begin); hit.removeEventListener("click", begin);
          sound.unlock(); if (!introRun) introRun = playIntro(); resolve(); };
        window.addEventListener("keydown", begin);
        hit.addEventListener("click", begin);
      });
    }
  }
  overlay.remove();
  if (introRun) await introRun;
}

/** If the boot did not play the intro (it ran earlier in this session, before the video existed), play it now. */
export async function maybeIntro(): Promise<void> {
  if (introRun || !(await introWanted())) return;
  introRun = playIntro();
  await introRun;
}
