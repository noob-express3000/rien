// Sound comes from small recorded files in /sound (see docs/SOUND_BRIEF.md and scripts/build_sound.py), played through Web Audio.
// Where a file is missing, still loading or cannot be decoded, the older synthesised version plays instead (or nothing, for the
// sounds that never had one). Nothing plays until the participant has interacted (Begin, or any click when resuming).
import { createLoader } from "./soundfiles";

const KEY = "rien.muted";
const VOLUME = 0.15;

let ctx: AudioContext | null = null;
let master: GainNode | null = null;
let drone: { stop: () => void } | null = null;

// The ambient beds (boot/chat/deep/reveal/study) sit well under the effects; bed-analyse is real instrumental music, the one
// deliberate exception to "no melody you'd hum" (docs/SOUND_BRIEF.md), so it stays louder (owner, 2026-11-29: the ambient
// "static" beds played too loud, but "unless it's the song in analyse").
const BED_LEVEL = 0.4;
const BED_LEVEL_MUSIC = 0.6;
const FILES = ["fx-tick", "fx-reply", "fx-flag", "fx-click", "fx-page", "fx-menu", "fx-ask", "fx-error", "fx-exit", "fx-unlock",
  "fx-reveal", "fx-right", "fx-wrong", "fx-logo", "bed-chat"];
/** The shortest gap between two plays of one effect (default 0.25 s). Nothing that comes with a visual repeats more than 3 times a
 *  second, so the ticks are held to 0.3 s. fx-click is the one exception: it is direct feedback on a tap, not tied to a visual that
 *  repeats by itself, and holding a fast clicker to 3 a second would feel dead. */
const GAP: Record<string, number> = { "fx-tick": 0.3, "fx-click": 0.1 };
/** Per-effect level, multiplying the shared master gain (default 1). Owner, 2026-12-01: "the sound played when messages
 *  appear is awesome but is too low" -- raised a step without touching VOLUME (that would make every other effect louder
 *  too, which was not the complaint). */
const LEVEL: Record<string, number> = { "fx-reply": 1.35 };
const lastPlayed: Record<string, number> = {};

export type Bed = "boot" | "chat" | "deep" | "reveal" | "study" | "analyse";
let bedNow: { name: Bed; gain: GainNode; src: AudioBufferSourceNode } | null = null;
let bedWant: Bed | null = null;
let preloaded = false;
let deepWanted = false;   // the chat has reached the turn where the bed should deepen
let deepHeard = false;    // the deep bed really started (audibly) in this chat
let videoDuckCount = 0;   // >0 while a lesson video is playing: the bed stays silent under it (see duckForVideo)

function canOgg(): boolean {
  try { return new Audio().canPlayType('audio/ogg; codecs="opus"') !== ""; } catch { return false; }
}

const files = createLoader<AudioBuffer>(
  async (url) => {
    const r = await fetch(url, { credentials: "same-origin" });
    if (!r.ok) throw new Error(String(r.status));
    return r.arrayBuffer();
  },
  (bytes) => new Promise<AudioBuffer>((ok, bad) => { if (!ctx) bad(new Error("no audio")); else ctx.decodeAudioData(bytes, ok, bad); }),
  canOgg(),
);

// fx-logo is the one file that must be ready the moment the first tap resolves (logoReady() only gets a 1.5 s safety
// cap after that, not a real guarantee) -- fetching and decoding a file needs no gesture, only playing one does, so
// this starts that work as soon as possible instead of racing a cold-cache fetch against the tap (owner, 2026-12-02:
// "it was the first sting... but now its working somehow" -- a first, cold load losing that race and a second,
// cached load winning it is exactly what that looked like). Deferred one tick (setTimeout 0) rather than run inline
// here: audio() calls sound.muted(), and `sound` (the export below) is still in the temporal dead zone for a const
// at this point in the module's own top-to-bottom evaluation -- calling it inline threw "Cannot access 's' before
// initialization" on every real load. One tick is enough for the module to finish initializing first.
setTimeout(() => { void audio(); void files.load("fx-logo"); }, 0);

/** Plays a recorded one-shot. False means nothing was played (not decoded yet, or missing): the caller uses its synth. */
function playFile(name: string): boolean {
  const c = audio();
  if (!c || !master || c.state !== "running") return false;
  const buf = files.get(name);
  if (!buf) return false;
  const now = c.currentTime;
  if (now - (lastPlayed[name] ?? -9) < (GAP[name] ?? 0.25)) return true;  // too soon: skipped, and the synth must not fill in
  lastPlayed[name] = now;
  const src = c.createBufferSource();
  src.buffer = buf;
  const level = LEVEL[name] ?? 1;
  if (level === 1) { src.connect(master); } else { const g = c.createGain(); g.gain.value = level; src.connect(g).connect(master); }
  src.start();
  return true;
}

function startBed(name: Bed, buf: AudioBuffer, secs: number): void {
  const c = audio();
  if (!c || !master) return;
  const old = bedNow;
  const gain = c.createGain();
  const t = c.currentTime;
  // if a video is already playing (a bed starting under an open lesson, e.g. "Ask RIEN" from inside Study), come up
  // silent and stay there -- duckForVideo has nothing to ramp down from otherwise, since this bed did not exist yet
  const level = videoDuckCount > 0 ? 0 : (name === "analyse" ? BED_LEVEL_MUSIC : BED_LEVEL);
  gain.gain.setValueAtTime(0, t);
  gain.gain.linearRampToValueAtTime(level, t + secs);
  const src = c.createBufferSource();
  src.buffer = buf; src.loop = true;
  src.connect(gain).connect(master);
  src.start();
  bedNow = { name, gain, src };
  if (old) endBed(old, secs);
  if (name === "deep" && c.state === "running" && !sound.muted()) deepHeard = true;
  if (name === "chat") attemptDeep();  // also loads the deep bed, ready by the time the chat gets there
}

/** Starts the deep bed once the chat's own bed is playing and the deep recording is loaded. Safe to call at any time. */
function attemptDeep(): void {
  if (bedNow?.name !== "chat" || bedWant !== "chat") { if (!deepWanted) void files.load("bed-chat-deep"); return; }
  void files.load("bed-chat-deep").then((buf) => {
    if (buf && deepWanted && bedNow?.name === "chat" && bedWant === "chat") sound.bed("deep", 8);
  });
}

function endBed(b: NonNullable<typeof bedNow>, secs: number): void {
  const c = audio();
  if (!c) return;
  const t = c.currentTime;
  b.gain.gain.cancelScheduledValues(t);
  b.gain.gain.setValueAtTime(b.gain.gain.value, t);
  b.gain.gain.linearRampToValueAtTime(0, t + secs);
  setTimeout(() => { try { b.src.stop(); b.gain.disconnect(); } catch { /* already stopped */ } }, secs * 1000 + 200);
}

function synthDrone(): void {
  const c = audio();
  if (!c || !master || drone) return;
  const out = c.createGain();
  out.gain.setValueAtTime(0, c.currentTime);
  out.gain.linearRampToValueAtTime(0.55, c.currentTime + 3);
  const filter = c.createBiquadFilter();
  filter.type = "lowpass"; filter.frequency.value = 190; filter.Q.value = 6;
  const lfo = c.createOscillator(); const lfoGain = c.createGain();
  lfo.frequency.value = 0.07; lfoGain.gain.value = 70;
  lfo.connect(lfoGain).connect(filter.frequency);
  const oscs = [55, 55.6, 41.2].map((f, i) => {
    const o = c.createOscillator();
    o.type = i === 2 ? "sine" : "sawtooth"; o.frequency.value = f;
    o.connect(filter); o.start();
    return o;
  });
  filter.connect(out).connect(master);
  lfo.start();
  drone = {
    stop() {
      const t = c.currentTime;
      out.gain.cancelScheduledValues(t);
      out.gain.setTargetAtTime(0, t, 0.4);
      setTimeout(() => { oscs.forEach((o) => o.stop()); lfo.stop(); out.disconnect(); }, 2500);
    },
  };
}

function audio(): AudioContext | null {
  if (ctx) return ctx;
  const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AC) return null;
  ctx = new AC();
  master = ctx.createGain();
  master.gain.value = sound.muted() ? 0 : VOLUME;
  master.connect(ctx.destination);
  return ctx;
}

function noise(c: AudioContext, seconds: number): AudioBufferSourceNode {
  const buf = c.createBuffer(1, Math.max(1, Math.floor(c.sampleRate * seconds)), c.sampleRate);
  const d = buf.getChannelData(0);
  for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
  const src = c.createBufferSource();
  src.buffer = buf;
  return src;
}

/** A backgrounded tab (Android keeps the page and its audio running) goes silent; coming back resumes only what we suspended,
 *  and not at all if the participant had muted meanwhile. Uses the same resume as unlock(). */
let suspendedByHide = false;
if (typeof document !== "undefined") {
  document.addEventListener("visibilitychange", () => {
    if (!ctx) return;
    if (document.hidden) {
      if (ctx.state === "running") { suspendedByHide = true; void ctx.suspend(); }
    } else if (suspendedByHide) {
      suspendedByHide = false;
      if (!sound.muted()) sound.unlock();
    }
  });
}

export const sound = {
  muted(): boolean { return localStorage.getItem(KEY) === "1"; },

  setMuted(m: boolean): void {
    localStorage.setItem(KEY, m ? "1" : "0");
    if (ctx && master) master.gain.setTargetAtTime(m ? 0 : VOLUME, ctx.currentTime, 0.05);
  },

  /** Call from a user gesture. Safe to call repeatedly. */
  unlock(): void {
    const c = audio();
    if (c && c.state === "suspended") void c.resume();
    if (c && !preloaded) { preloaded = true; FILES.forEach((f) => void files.load(f)); }
  },

  ready(): boolean { return !!ctx && ctx.state === "running"; },

  /** The chat's bed: the recorded one, or the synthesised drone if that file cannot be had. Fades in over a few seconds. */
  startDrone(): void {
    if (bedWant === "chat" || bedWant === "deep") return;
    sound.bed("chat");
  },

  /** Ends the chat's bed (and the synthesised drone). A bed that belongs to another place is left alone. */
  stopDrone(): void {
    if (bedWant === "chat" || bedWant === "deep") sound.bed(null);
    deepWanted = false;
    drone?.stop(); drone = null;
  },

  /** Crossfades to a bed (or to none), over `secs`. A bed that is not loaded yet starts when it is; if it never loads, the chat gets
   *  its synthesised drone and the others stay silent. Every view calls this on entry (frame.ts's goChat/goReveal/goStudy/
   *  goAnalyse each set their own bed), so it doubles as the one place that is guaranteed to run on every navigation --
   *  a safety net for duckForVideo: if a lesson video was mid-play and its iframe got torn out of the DOM some other way
   *  than Study's own teardown (a rare path, but nothing guarantees there is only one), the postMessage listener can
   *  never hear from it again to release the duck itself, so this checks the DOM directly and clears any duck left
   *  with nothing still claiming it (owner, 2026-12-02: ducking that never came back would be worse than not ducking). */
  bed(name: Bed | null, secs = 3): void {
    if (videoDuckCount > 0 && !document.querySelector('.lesson-video iframe[data-yt-playing="1"]')) {
      videoDuckCount = 0;
      if (bedNow && ctx) {
        const t = ctx.currentTime, base = bedNow.name === "analyse" ? BED_LEVEL_MUSIC : BED_LEVEL;
        bedNow.gain.gain.cancelScheduledValues(t);
        bedNow.gain.gain.setValueAtTime(bedNow.gain.gain.value, t);
        bedNow.gain.gain.linearRampToValueAtTime(base, t + 0.4);
      }
    }
    bedWant = name;
    if (!name) { if (bedNow) endBed(bedNow, secs); bedNow = null; return; }
    if (bedNow?.name === name || !audio()) return;
    const file = `bed-${name === "deep" ? "chat-deep" : name}`;
    void files.load(file).then((buf) => {
      if (bedWant !== name || bedNow?.name === name) return;  // plans changed while it loaded
      if (buf) startBed(name, buf, secs);
      else if (name === "deep") sound.bed("chat", secs);
      else if (name === "chat") synthDrone();
    });
  },

  /** Later in the chat the bed goes lower and closer (disclosed on the reveal's last page). Only if the recording is there. */
  deepen(): void {
    deepWanted = true;
    attemptDeep();  // if the chat bed is still loading, it calls this again when it starts
  },

  /** True only if the deep bed actually played in this chat (the reveal's disclosure depends on it). */
  deepHeard(): boolean { return deepHeard; },

  /** A new chat begins: nothing has been heard yet. */
  resetDeep(): void { deepHeard = false; deepWanted = false; },

  /** Lets something with its own soundtrack (a lesson's embedded video) have the room: fades the ambient bed out while
   *  `playing` is true, restores it when not. Only the bed, never the UI effects (a click or a tick is still a direct
   *  reaction to a tap, not something competing with the video for attention). A ref count, not a flag -- two embeds
   *  are never expected at once, but nothing here assumes only one is ever asked for, so a second video starting while
   *  the first still holds the duck cannot cause the first's `false` call to bring the bed back under it (owner,
   *  2026-12-02: "we cannot be having bg music and a video playing simultaneously"). Ducks whatever bed is actually
   *  playing when asked; does not start or stop one on its own. */
  duckForVideo(playing: boolean): void {
    videoDuckCount = Math.max(0, videoDuckCount + (playing ? 1 : -1));
    if (!bedNow || !ctx) return;
    const t = ctx.currentTime;
    const base = bedNow.name === "analyse" ? BED_LEVEL_MUSIC : BED_LEVEL;
    bedNow.gain.gain.cancelScheduledValues(t);
    bedNow.gain.gain.setValueAtTime(bedNow.gain.gain.value, t);
    bedNow.gain.gain.linearRampToValueAtTime(videoDuckCount > 0 ? 0 : base, t + 0.4);
  },

  /** A single descending sting when the reveal opens. */
  sting(): void {
    if (playFile("fx-reveal")) return;
    const c = audio();
    if (!c || !master) return;
    const t = c.currentTime;
    const g = c.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.9, t + 0.04);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 1.6);
    const o = c.createOscillator();
    o.type = "sawtooth";
    o.frequency.setValueAtTime(880, t);
    o.frequency.exponentialRampToValueAtTime(48, t + 1.4);
    const n = noise(c, 1.2);
    const bp = c.createBiquadFilter();
    bp.type = "bandpass"; bp.frequency.setValueAtTime(2400, t); bp.frequency.exponentialRampToValueAtTime(200, t + 1.2);
    o.connect(g); n.connect(bp).connect(g); g.connect(master);
    o.start(t); n.start(t); o.stop(t + 1.7); n.stop(t + 1.3);
  },

  /** Short relay click for every button press. Feedback only. */
  click(): void {
    if (playFile("fx-click")) return;
    const c = audio();
    if (!c || !master || c.state !== "running") return;
    const t = c.currentTime;
    const o = c.createOscillator();
    o.type = "square";
    o.frequency.setValueAtTime(1800, t);
    o.frequency.exponentialRampToValueAtTime(420, t + 0.025);
    const g = c.createGain();
    g.gain.setValueAtTime(0.22, t); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.04);
    o.connect(g).connect(master);
    o.start(t); o.stop(t + 0.045);
  },

  /** RIEN replied: a low two-note terminal chime, slightly detuned. Owner, 2026-12-01: "the sound played when messages
   *  appear is awesome but is too low" -- the synth's own peak gain is raised a step (0.45 -> 0.62); fx-reply's recorded
   *  file is unaffected (its own level lives in the asset, see docs/SOUND_BRIEF.md), this only reaches the fallback
   *  synth when the file has not loaded or failed. */
  reply(): void {
    if (playFile("fx-reply")) return;
    const c = audio();
    if (!c || !master || c.state !== "running") return;
    const t = c.currentTime;
    [[392, 0], [277.2, 0.11]].forEach(([f, dt]) => {
      const o = c.createOscillator(); const o2 = c.createOscillator();
      o.type = "triangle"; o2.type = "sine";
      o.frequency.value = f; o2.frequency.value = f * 1.006;
      const g = c.createGain();
      g.gain.setValueAtTime(0.0001, t + dt);
      g.gain.exponentialRampToValueAtTime(0.62, t + dt + 0.015);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dt + 0.32);
      o.connect(g); o2.connect(g); g.connect(master!);
      o.start(t + dt); o2.start(t + dt); o.stop(t + dt + 0.34); o2.stop(t + dt + 0.34);
    });
  },

  /** Rubber-stamp thud when a reply is flagged. */
  stamp(): void {
    if (playFile("fx-flag")) return;
    const c = audio();
    if (!c || !master || c.state !== "running") return;
    const t = c.currentTime;
    const o = c.createOscillator();
    o.type = "sine"; o.frequency.setValueAtTime(140, t); o.frequency.exponentialRampToValueAtTime(55, t + 0.12);
    const g = c.createGain();
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.9, t + 0.005);
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.18);
    const n = noise(c, 0.06); const lp = c.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 900;
    const ng = c.createGain(); ng.gain.setValueAtTime(0.5, t); ng.gain.exponentialRampToValueAtTime(0.0001, t + 0.06);
    o.connect(g).connect(master); n.connect(lp).connect(ng).connect(master);
    o.start(t); n.start(t); o.stop(t + 0.2); n.stop(t + 0.07);
  },

  /** Soft typewriter tick for the Rewind. */
  tick(): void {
    if (playFile("fx-tick")) return;
    const c = audio();
    if (!c || !master || c.state !== "running") return;
    const t = c.currentTime;
    const n = noise(c, 0.03);
    const bp = c.createBiquadFilter();
    bp.type = "bandpass"; bp.frequency.value = 2600 + Math.random() * 900; bp.Q.value = 3;
    const g = c.createGain();
    g.gain.setValueAtTime(0.35, t); g.gain.exponentialRampToValueAtTime(0.0001, t + 0.03);
    n.connect(bp).connect(g).connect(master);
    n.start(t); n.stop(t + 0.035);
  },

  /** The exit: a CRT switching off. */
  exit(): void { playFile("fx-exit"); },
  /** Moving between reveal pages. */
  page(): void { playFile("fx-page"); },
  /** The menu opens or closes. */
  menu(): void { playFile("fx-menu"); },
  /** A question (the "this ends the chat" kind of prompt). */
  ask(): void { playFile("fx-ask"); },
  /** Something failed (network, rate limit). */
  error(): void { playFile("fx-error"); },
  /** Study unlocks. */
  unlockStudy(): void { playFile("fx-unlock"); },
  /** A quiz answer was right or wrong; without the recordings it is the reply sound, as before. */
  right(): void { if (!playFile("fx-right")) sound.reply(); },
  wrong(): void { if (!playFile("fx-wrong")) sound.reply(); },

  /** The logo flash, just before the boot sequence: static resolving into a tone. No synthesised fallback (nothing
   *  this specific is worth faking) -- if the file is not loaded yet, this plays nothing, same as any other one-shot
   *  that never waits for a file (docs/SOUND_BRIEF.md). Unlike every other one-shot, boot.ts calls logoReady() first
   *  and actually waits for it: the logo flash is the very first sound the whole load has a chance to play, so unlike
   *  an effect tied to something the participant later triggers many times over (a click, a reply), there is no second
   *  chance if the fetch is still in flight the one time this fires (owner, 2026-12-02: "the logo is shown without the
   *  sound playing" -- unlock() starts the fetch but never waits for it, and this was the one caller that needed to).*/
  logo(): void { playFile("fx-logo"); },

  /** Resolves once fx-logo has either loaded or failed, or 1.5 s pass, whichever is first -- a slow connection must
   *  never hang the one tap the whole load needs on a network request; it just means logo() plays nothing that time,
   *  the same silent-is-fine fallback every other effect already has (docs/SOUND_BRIEF.md). unlock() already started
   *  the fetch; this waits for that same request (createLoader dedupes by name) instead of racing it. */
  async logoReady(): Promise<void> {
    await Promise.race([files.load("fx-logo"), new Promise((r) => setTimeout(r, 1500))]);
  },
};
