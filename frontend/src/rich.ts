// Inline emphasis in Rien's replies. The models write a little markdown (in the simulations: *italics* in about 9% of replies,
// rarely `code`), and showing the raw asterisks looked broken. This renders only *em*, _em_, **strong** and `code`, as real
// elements built from text nodes: never innerHTML, never links or anything else. A marker that does not pair up cleanly, or that
// looks like arithmetic ("5 * 3"), stays as typed.

export type Span = { kind: "text" | "em" | "strong" | "code"; text: string };

// An opening marker must follow a non-word character (or the start) and be followed by a non-space; a closing marker must
// follow a non-space and be followed by a non-word character (or the end). That rules out "5 * 3", "2*3*4" and snake_case.
const RULES: Array<{ kind: Span["kind"]; re: RegExp }> = [
  { kind: "code", re: /`([^`\n]+)`/y },
  { kind: "strong", re: /\*\*(?=\S)([^*\n]*?\S)\*\*(?![\w*])/y },
  { kind: "em", re: /\*(?=[^\s*])([^*\n]*?[^\s*])\*(?![\w*])/y },
  { kind: "em", re: /_(?=[^\s_])([^_\n]*?[^\s_])_(?!\w)/y },
];

export function parseInline(src: string): Span[] {
  const out: Span[] = [];
  let text = "";
  const flush = () => { if (text) { out.push({ kind: "text", text }); text = ""; } };
  let i = 0;
  while (i < src.length) {
    const prev = i === 0 ? "" : src[i - 1];
    const canOpen = !/\w/.test(prev);  // a marker glued to a word ("it*is") is not emphasis
    let matched = false;
    if (canOpen && (src[i] === "*" || src[i] === "_" || src[i] === "`")) {
      for (const { kind, re } of RULES) {
        re.lastIndex = i;
        const m = re.exec(src);
        if (m) { flush(); out.push({ kind, text: m[1] }); i = re.lastIndex; matched = true; break; }
      }
    }
    if (!matched) { text += src[i]; i += 1; }
  }
  flush();
  return out;
}

/** Rien's text as DOM nodes: text, <em>, <strong>, <code>. Line breaks are kept by the bubble's `white-space: pre-wrap`. */
export function richNodes(src: string): Node[] {
  return parseInline(src).map((s) => {
    if (s.kind === "text") return document.createTextNode(s.text);
    const tag = document.createElement(s.kind === "em" ? "em" : s.kind === "strong" ? "strong" : "code");
    tag.textContent = s.text;
    return tag;
  });
}

/** The same text with the markers removed (for places that show plain text). */
export const plainText = (src: string): string => parseInline(src).map((s) => s.text).join("");
