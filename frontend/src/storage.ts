// Where a saved session token lives. Pure browser storage, no DOM, so it is unit-tested.
export interface Saved { id: string; token: string }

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
        const p = v ? (JSON.parse(v) as Partial<Saved>) : null;
        return p && typeof p.id === "string" && typeof p.token === "string" ? { id: p.id, token: p.token } : null;
      } catch { return null; }
    },
    set(v: Saved) { try { localStorage.setItem(key, JSON.stringify(v)); } catch { /* storage full or blocked: the chat still works this visit */ } },
    clear() { try { localStorage.removeItem(key); sessionStorage.removeItem(key); } catch { /* nothing to clear */ } },
  };
}
