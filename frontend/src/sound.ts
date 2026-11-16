// All sound is synthesized with Web Audio: no files, no third-party assets.
// Nothing plays until the participant has interacted (Begin, or any click when resuming).

const KEY = "rien.muted";
const VOLUME = 0.15;

let ctx: AudioContext | null = null;
let master: GainNode | null = null;
let drone: { stop: () => void } | null = null;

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

export const sound = {
  muted(): boolean { return localStorage.getItem(KEY) === "1"; },

  setMuted(m: boolean): void {
    localStorage.setItem(KEY, m ? "1" : "0");
    if (ctx && master) master.gain.setTargetAtTime(m ? 0 : VOLUME, ctx.currentTime, 0.05);
  },

  /** Call from a user gesture. Safe to call repeatedly. */
  unlock(): void { const c = audio(); if (c && c.state === "suspended") void c.resume(); },

  ready(): boolean { return !!ctx && ctx.state === "running"; },

  startDrone(): void {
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
  },

  stopDrone(): void { drone?.stop(); drone = null; },

  /** A single descending sting when the reveal opens. */
  sting(): void {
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

  /** RIEN replied: a low two-note terminal chime, slightly detuned. */
  reply(): void {
    const c = audio();
    if (!c || !master || c.state !== "running") return;
    const t = c.currentTime;
    [[392, 0], [277.2, 0.11]].forEach(([f, dt]) => {
      const o = c.createOscillator(); const o2 = c.createOscillator();
      o.type = "triangle"; o2.type = "sine";
      o.frequency.value = f; o2.frequency.value = f * 1.006;
      const g = c.createGain();
      g.gain.setValueAtTime(0.0001, t + dt);
      g.gain.exponentialRampToValueAtTime(0.45, t + dt + 0.015);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dt + 0.32);
      o.connect(g); o2.connect(g); g.connect(master!);
      o.start(t + dt); o2.start(t + dt); o.stop(t + dt + 0.34); o2.stop(t + dt + 0.34);
    });
  },

  /** Rubber-stamp thud when a reply is flagged. */
  stamp(): void {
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
};
