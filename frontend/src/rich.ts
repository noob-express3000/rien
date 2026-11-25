// Inline emphasis in Rien's replies. The models write a little markdown (in the simulations: *italics* in about 9% of replies,
// rarely `code`), and showing the raw asterisks looked broken. This renders only *em*, _em_, **strong** and `code`, as real
// elements built from text nodes: never innerHTML, never links or anything else. A marker that does not pair up cleanly, or that
// looks like arithmetic ("5 * 3"), stays as typed.
//
// Fenced blocks (```…```, any language tag) are pulled out first, as their own "block" spans, and rendered as a <pre><code>
// box with its own monospace styling and a copy button — useful for a code review, a worked example, anything multi-line, not
// only programming (owner, 2026-11-25: "would be useful for more than just code"). Everything outside a fence still goes
// through the inline parser above.

export type Span = { kind: "text" | "em" | "strong" | "code" | "block"; text: string; lang?: string };

// Captures the language tag (group 1, may be empty) separately from the body (group 2), so a tag like "python" can be
// shown as a small label on the box instead of either being silently dropped (closed-fence path) or swallowed into the
// rendered code as its own first line (the open/unclosed path, before this fix -- caught live, 2026-11-25).
const FENCE_RE = /```([^\n`]*)\n?([\s\S]*?)```/g;
// A fence that opens but is cut off before it closes (the reply ran out, or the model just forgot) -- common enough in
// practice that leaving it as a wall of text with a stray "```python" line read as a bug, not a safety fallback. Matches an
// opening fence with no ``` anywhere after it, to the end of the string.
const OPEN_FENCE_RE = /```([^\n`]*)\n?([\s\S]*)$/;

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

/** Splits off fenced blocks first (so a stray backtick or asterisk inside one is never read as inline markup), then runs the
 *  inline parser on everything else. A closed fence anywhere becomes a block; if what is left after the last closed fence
 *  still has an unclosed one (the reply was cut off before the closing ```), that trailing part becomes a block too, up to
 *  the end of the text -- rather than showing the raw "```python" marker and the code as a wall of text. */
export function parseBlocks(src: string): Span[] {
  const out: Span[] = [];
  let last = 0;
  for (const m of src.matchAll(FENCE_RE)) {
    if (m.index === undefined) continue;
    if (m.index > last) out.push(...parseInline(src.slice(last, m.index)));
    out.push({ kind: "block", text: m[2].replace(/\n$/, ""), lang: m[1].trim() || undefined });
    last = m.index + m[0].length;
  }
  const rest = src.slice(last);
  const open = OPEN_FENCE_RE.exec(rest);
  if (open) {
    out.push({ kind: "block", text: open[2].replace(/\n$/, ""), lang: open[1].trim() || undefined });
  } else if (rest) {
    out.push(...parseInline(rest));
  }
  return out;
}

/** Rien's text as DOM nodes: text, <em>, <strong>, <code>, and a <pre><code> box per fenced block, with its own copy button.
 *  Line breaks outside a block are kept by the bubble's `white-space: pre-wrap`. */
export function richNodes(src: string): Node[] {
  return parseBlocks(src).map((s) => {
    if (s.kind === "text") return document.createTextNode(s.text);
    if (s.kind === "block") return codeBlock(s.text, s.lang);
    const tag = document.createElement(s.kind === "em" ? "em" : s.kind === "strong" ? "strong" : "code");
    tag.textContent = s.text;
    return tag;
  });
}

function codeBlock(text: string, lang?: string): HTMLElement {
  const wrap = document.createElement("div");
  wrap.className = "codeblock";
  const pre = document.createElement("pre");
  const code = document.createElement("code");
  code.textContent = text;
  pre.append(code);
  const head = document.createElement("div");
  head.className = "codeblock-head";
  if (lang) {
    const label = document.createElement("span");
    label.className = "codeblock-lang";
    label.textContent = lang;
    head.append(label);
  }
  const copy = document.createElement("button");
  copy.type = "button";
  copy.className = "ghost code-copy";
  copy.setAttribute("aria-label", "Copy");
  copy.textContent = "Copy";
  copy.addEventListener("click", () => {
    void navigator.clipboard?.writeText(text).then(() => {
      copy.textContent = "Copied";
      setTimeout(() => { copy.textContent = "Copy"; }, 1500);
    });
  });
  head.append(copy);
  wrap.append(head, pre);
  return wrap;
}

/** The same text with the markers removed (for places that show plain text). */
export const plainText = (src: string): string => parseBlocks(src).map((s) => s.text).join("");
