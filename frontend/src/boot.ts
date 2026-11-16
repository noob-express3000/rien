// First load of a browser session: a short boot sequence, then (if the owner supplied one) the Dr. Nefarious intro.
// Both are skippable with any key or click, both play once per session, and neither plays under reduced motion.
import { api } from "./api";
import { el } from "./dom";
import { sleep } from "./frame";
import { sound } from "./sound";

const BOOTED = "rien.booted";
const LINES = [
  "RIEN OS v1.0", "MEM CHECK ............. 64K OK", "LINK ................. eu-north-1", "RETENTION ............ short",
  "LOADING CONSCIENCE ..... FAILED", "CONTINUING ANYWAY", "",
];

export const reducedMotion = (): boolean =>
  document.documentElement.classList.contains("reduce-motion") || (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false);

function overlayWith(child: HTMLElement): HTMLElement {
  const o = el("div", { class: "overlay boot-overlay" }, child);
  document.body.append(o);
  return o;
}

async function skippable(run: (stop: () => boolean) => Promise<void>, overlay: HTMLElement): Promise<void> {
  let stopped = false;
  const stop = () => { stopped = true; };
  window.addEventListener("keydown", stop, { once: true });
  overlay.addEventListener("pointerdown", stop, { once: true });
  await run(() => stopped);
  overlay.remove();
}

export async function bootSequence(): Promise<void> {
  if (sessionStorage.getItem(BOOTED) || reducedMotion()) { sessionStorage.setItem(BOOTED, "1"); return; }
  sessionStorage.setItem(BOOTED, "1");
  const pre = el("pre", { class: "boot" });
  const hint = el("p", { class: "k" }, "press any key");
  const overlay = overlayWith(el("div", {}, pre, hint));
  await skippable(async (stopped) => {
    for (const line of LINES) {
      if (stopped()) return;
      pre.textContent += `${line}\n`;
      sound.tick();
      await sleep(line.includes("FAILED") ? 650 : 260);
    }
  }, overlay);
}

/** Plays /intro.mp4 once per session if the file exists and is small enough. Absent file: nothing happens. */
export async function maybeIntro(): Promise<void> {
  if (sessionStorage.getItem("rien.intro") || reducedMotion()) return;
  try {
    const info = await api.intro();
    if (!info.available || info.bytes > 3_000_000) return;
  } catch { return; }
  sessionStorage.setItem("rien.intro", "1");
  const video = el("video", { src: "/intro.mp4", playsinline: true, autoplay: true });
  const skip = el("button", { class: "ghost skip", type: "button" }, "SKIP");
  const overlay = overlayWith(el("div", { class: "intro" }, video, skip));
  await new Promise<void>((resolve) => {
    const done = () => { overlay.remove(); resolve(); };
    video.addEventListener("ended", done);
    video.addEventListener("error", done);
    skip.addEventListener("click", done);
    void (video as HTMLVideoElement).play().catch(done);  // blocked autoplay: skip rather than hang
  });
}
