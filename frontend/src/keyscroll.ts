// Up, Down, Page Up/Down, Home and End scroll whatever is on screen, on every view. The page itself never scrolls (body is
// overflow: hidden); each view scrolls inside its own box, and the browser only scrolls a box that holds the focus. Focus often
// sits elsewhere (a title, a button bar, nothing), so the keys did nothing. This finds the right box and scrolls it.

const KEYS = new Set(["ArrowDown", "ArrowUp", "PageDown", "PageUp", "Home", "End"]);

const scrolls = (e: Element): boolean => {
  const st = getComputedStyle(e);
  return /(auto|scroll)/.test(st.overflowY) && e.scrollHeight > e.clientHeight + 1;
};

/** The box to scroll: the focused element's own scrolling ancestor, else the biggest scrolling box in the top layer (an open
 *  dialog or the menu first, so the page behind it stays still). */
function target(from: Element | null): HTMLElement | null {
  for (let e = from; e && e !== document.body; e = e.parentElement) if (scrolls(e)) return e as HTMLElement;
  const layers = [...document.querySelectorAll<HTMLElement>(".overlay, .drawer")];
  const layer = layers[layers.length - 1] ?? document.body;
  let best: HTMLElement | null = null;
  for (const e of layer.querySelectorAll<HTMLElement>("*")) {
    if (e.offsetParent === null || !scrolls(e)) continue;
    if (!best || e.clientHeight * e.clientWidth > best.clientHeight * best.clientWidth) best = e;
  }
  return best;
}

export function installKeyScroll(): void {
  window.addEventListener("keydown", (ev) => {
    if (ev.defaultPrevented || ev.altKey || ev.ctrlKey || ev.metaKey || !KEYS.has(ev.key)) return;
    const t = ev.target as HTMLElement | null;
    // controls that own these keys keep them: typing, lists, sliders, radio groups
    if (t?.closest?.("input, textarea, select, [contenteditable=''], [contenteditable='true'], [role='slider'], [role='listbox']")) return;
    const box = target(t && t !== document.body ? t : null);
    if (!box) return;
    ev.preventDefault();
    const page = box.clientHeight * 0.85;
    const step = { ArrowDown: 60, ArrowUp: -60, PageDown: page, PageUp: -page }[ev.key];
    if (step !== undefined) box.scrollBy({ top: step });
    else box.scrollTop = ev.key === "Home" ? 0 : box.scrollHeight;
  });
}
