// Loading the recorded sound files (frontend/public/sound), kept apart from sound.ts so the fallback rules can be tested without a
// browser. A file that cannot be fetched or decoded is remembered as failed and never asked for again: the caller then uses the
// synthesised version, or stays silent. Nothing here throws.

/** Same-origin path of a sound file. Opus in Ogg where the browser can play it, MP3 everywhere else (older Safari). */
export function soundUrl(name: string, ogg: boolean): string {
  return `/sound/${name}.${ogg ? "ogg" : "mp3"}`;
}

/** Does this look like an Ogg or MP3 file? A static server that has no such file may answer with the HTML page instead. */
export function looksLikeAudio(b: ArrayBuffer): boolean {
  const v = new Uint8Array(b, 0, Math.min(4, b.byteLength));
  if (v.length < 3) return false;
  if (v[0] === 0x4f && v[1] === 0x67 && v[2] === 0x67) return true;  // "Ogg"
  if (v[0] === 0x49 && v[1] === 0x44 && v[2] === 0x33) return true;  // "ID3"
  return v[0] === 0xff && (v[1] & 0xe0) === 0xe0;                    // an MPEG frame header
}

export interface Loader<T> {
  /** The decoded file if it is ready now; otherwise undefined, and loading starts in the background. */
  get(name: string): T | undefined;
  /** Resolves with the decoded file, or null if it is missing or broken. Safe to call again: one request per name, ever. */
  load(name: string): Promise<T | null>;
  failed(name: string): boolean;
}

export function createLoader<T>(fetchBytes: (url: string) => Promise<ArrayBuffer>, decode: (bytes: ArrayBuffer) => Promise<T>, ogg: boolean): Loader<T> {
  const ready = new Map<string, T>();
  const pending = new Map<string, Promise<T | null>>();
  const failed = new Set<string>();
  const load = (name: string): Promise<T | null> => {
    const have = ready.get(name);
    if (have !== undefined) return Promise.resolve(have);
    let p = pending.get(name);
    if (!p) {
      p = (async () => {
        try {
          const bytes = await fetchBytes(soundUrl(name, ogg));
          if (!looksLikeAudio(bytes)) throw new Error("not an audio file");
          const buf = await decode(bytes);
          ready.set(name, buf);
          return buf;
        } catch {
          failed.add(name);
          return null;
        }
      })();
      pending.set(name, p);
    }
    return p;
  };
  return {
    get(name) { const b = ready.get(name); if (b === undefined && !pending.has(name)) void load(name); return b; },
    load,
    failed: (name) => failed.has(name),
  };
}

/** The reveal's disclosure for the deepening chat bed. Only said when that bed really played in this chat (never unconditionally). */
export const DEEP_DISCLOSURE = "The background sound got lower and closer as the chat went on.";
export function deepDisclosure(heard: boolean): string | null { return heard ? DEEP_DISCLOSURE : null; }
