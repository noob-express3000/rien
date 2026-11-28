// Where a saved session token lives. Pure browser storage, no DOM, so it is unit-tested.
export interface Saved { id: string; token: string }

/** The agreement keeps a chat for 72 hours (docs/EULA.md); a token older than that is dead on the server, so it is dropped here. */
export const TOKEN_TTL_MS = 72 * 60 * 60 * 1000;

/** A saved token in localStorage; a value left in sessionStorage by an older page is moved across. A damaged value reads as none. */
export function stored(key: string) {
  return {
    get(): Saved | null {
      try {
        let v = localStorage.getItem(key);
        if (!v) {
          v = sessionStorage.getItem(key);
          if (v) { localStorage.setItem(key, v); sessionStorage.removeItem(key); }
        }
        const p = v ? (JSON.parse(v) as Partial<Saved> & { at?: number }) : null;
        if (!p || typeof p.id !== "string" || typeof p.token !== "string") return null;
        // a value saved before the time was recorded starts its 72 hours now
        if (typeof p.at !== "number") localStorage.setItem(key, JSON.stringify({ id: p.id, token: p.token, at: Date.now() }));
        else if (Date.now() - p.at > TOKEN_TTL_MS || p.at > Date.now() + 60_000) { localStorage.removeItem(key); return null; }
        return { id: p.id, token: p.token };
      } catch { return null; }
    },
    set(v: Saved) { try { localStorage.setItem(key, JSON.stringify({ id: v.id, token: v.token, at: Date.now() })); } catch { /* storage full or blocked: the chat still works this visit */ } },
    clear() { try { localStorage.removeItem(key); sessionStorage.removeItem(key); } catch { /* nothing to clear */ } },
  };
}
