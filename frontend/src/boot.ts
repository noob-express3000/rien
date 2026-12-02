// Every load: a short boot sequence, then (if the owner supplied one) the Dr. Nefarious intro. This used to run once per
// browser session (a BOOTED/INTRO sessionStorage flag skipped it on a reload) -- that made sense while a reload was a
// recovery action to get out of the way of quickly. Owner, 2026-11-25: "our site doesn't need to be reloaded for
// anything... leaning into the old computer vibe... having it go through the entire sequence would be fun and coherent."
// A reload is now a deliberate choice, read the same as "you just switched the machine on", so it gets the full ceremony
// every time, unconditionally -- including under reduced motion (owner, same note: "reduced motion is not an option
// during boot. We use motion."). This changes only the gating, not the sequence itself: nothing about the chat session
// (localStorage's separate "rien.session" key) is touched, so a reload still finds the chat exactly as it was.
// Browsers allow sound only after a tap or a key press, so the intro starts from one: the press that skips the boot text, or, if
// there was none, a "press any key" that the boot screen ends on.
import { api } from "./api";
import { el } from "./dom";
import { sleep } from "./frame";
import { sound } from "./sound";

const LINES = [
  "RIEN OS v1.0", "MEM CHECK ............. 64K OK", "LINK ................. eu-north-1", "RETENTION ............ short",
  "LOADING CONSCIENCE ..... FAILED", "CONTINUING ANYWAY", "",
];

const touch = (): boolean => window.matchMedia?.("(pointer: coarse)").matches ?? false;

function overlayWith(child: HTMLElement): HTMLElement {
  const o = el("div", { class: "overlay boot-overlay" }, child);
  document.body.append(o);
  return o;
}

/** Is there an intro to play? Asked while the boot text types, so the answer is ready before anyone presses. */
async function introWanted(): Promise<boolean> {
  try {
    const info = await api.intro();
    return info.available && info.bytes <= 3_000_000;
  } catch { return false; }
}

/** Plays /intro.mp4. Call it from inside a tap or key press: that is what lets the browser play the sound. If the browser still
 *  refuses sound, it plays muted with a SOUND ON button instead of being skipped. Resolves when it ends or is skipped. */
function playIntro(): Promise<void> {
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

/** The one tap the whole load needs. Browsers only allow sound after a real gesture, so everything that makes sound
 *  -- the logo's sting, the boot ticks, the intro -- has to happen after this single tap, with sound.unlock() called
 *  from directly inside it. Nothing past this point asks for another press: the logo, the boot text and the intro
 *  (if there is one) all run on their own timers once this resolves, though the boot text can still be skipped early
 *  by pressing again, same as before -- that's a shortcut offered, not a gate anyone has to clear. Owner, 2026-12-02:
 *  "move the tap-to-begin to before the logo... walks through the entire process without halting." */
async function tapToBegin(): Promise<void> {
  const hint = el("p", { class: "k boot-hint blink" }, touch() ? "tap to begin" : "press any key");
  const hit = el("button", { class: "boot-hit", type: "button", "aria-label": "Begin", "data-silent": "1" });
  const overlay = overlayWith(el("div", {}, hint, hit));
  hit.focus({ preventScroll: true });
  await new Promise<void>((resolve) => {
    const press = () => { window.removeEventListener("keydown", press); hit.removeEventListener("click", press); sound.unlock(); resolve(); };
    window.addEventListener("keydown", press, { once: true });
    hit.addEventListener("click", press, { once: true });
  });
  overlay.remove();
}

/** The logo, shown full-screen right after the tap. Sound is already unlocked by then, so the sting (fx-logo: a burst
 *  of static resolving into a clean tone, docs/SOUND_BRIEF.md) just plays on its own -- no second press needed. Holds
 *  a beat past the sting's own length before handing off to the boot sequence below, untouched. Owner, 2026-12-02:
 *  logo #9, sting "at full blast". No visual countdown: the hold time is driven by the sound's own length, not a
 *  hardcoded guess at how long it runs, so the two can never drift out of sync with each other. */
async function logoFlash(): Promise<void> {
  const img = el("img", { src: "/logo.png", alt: "", class: "logo-flash-img" });
  const overlay = overlayWith(el("div", { class: "logo-flash" }, img));
  sound.logo();
  await sleep(4200);  // fx-logo is 4.0 s; a short beat past the end before the handoff to boot
  overlay.remove();
}

export async function bootSequence(): Promise<void> {
  await tapToBegin();
  await logoFlash();
  const wanted = introWanted();
  let ready = false;
  let settled = false;
  let pressed = false;
  void wanted.then((v) => { ready = v; settled = true; });
  const pre = el("pre", { class: "boot" });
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
    // Whether the server has answered yet or not, start the intro from inside this press: that is what lets the browser
    // play sound. If it turns out there is no intro (settles to false moments later), `playIntro` finding no video just
    // ends the overlay quickly -- better that than missing the one window a press gives for sound.
    if (!introRun && (ready || !settled)) introRun = playIntro();
  };
  window.addEventListener("keydown", press, { once: true });
  hit.addEventListener("click", press, { once: true });
  for (const [n, line] of LINES.entries()) {
    if (pressed) break;
    pre.textContent += `${line}\n`;
    if (n % 2 === 0) sound.tick();  // lines come about four a second: tick every other one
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
