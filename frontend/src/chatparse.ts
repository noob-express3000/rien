// Reads a pasted chat into messages and puts a finding on the message it belongs to. Pure (no DOM), so it is unit-tested.
import type { Finding } from "./api.ts";

export interface Msg { speaker: string; text: string; side: "me" | "ai"; norm: string }
/** One key per person: "Sam", " sam " and "SAM" are the same speaker. */
export const speakerKey = (s: string): string => s.trim().replace(/\s+/g, " ").toLowerCase();
/** Same label rule as the server's (analyse.py _LABEL): "Sam: hi", "[21/11/2026, 10:15] Sam: hi", WhatsApp "21/11/2026, 10:15 - Sam: hi". */
const LABEL = /^\s*(?:\[[^\]\n]{4,30}\]\s*|\d{1,4}[./-]\d{1,2}[./-]\d{1,4},?\s+\d{1,2}:\d{2}(?::\d{2})?\s*(?:[APap]\.?[Mm]\.?)?\s*-\s*)?([\p{L}][\p{L}\p{N}_ .'’-]{0,29}?)\s*:(?=\s)\s*/u;
const words = (t: string): string[] => t.toLowerCase().match(/\{[a-z]+\}|[a-z0-9']+/g) ?? [];

/** The server trims the chat and reads CRLF as LF before it counts lines; doing the same here makes its `line` numbers ours. */
export const normaliseChat = (t: string): string => t.replace(/\r\n/g, "\n").trim();

/** One message per labelled line; a line with no label continues the message before it. The first speaker sits on the right
 *  (like "you"), everyone else on the left. A chat with no labels at all is one message per line. Returns the messages and,
 *  for every line of the chat, the message it belongs to. */
export function parseChat(raw: string): { msgs: Msg[]; lineMsg: number[] } {
  const lines = normaliseChat(raw).split("\n");
  const labelled = lines.some((l) => LABEL.test(l));
  const msgs: Msg[] = [];
  const lineMsg: number[] = [];
  let firstKey: string | null = null;  // the first named speaker sits on the right
  for (const l of lines) {
    const m = LABEL.exec(l);
    if (m || (!labelled && l.trim()) || (!msgs.length && l.trim())) {
      const speaker = m ? m[1].trim() : "";
      const key = speakerKey(speaker);
      if (firstKey === null && key) firstKey = key;
      const text = m ? l.slice(m[0].length) : l.trim();
      // an unlabelled chat (no names at all) is all one side; an orphan line before the first name sits on the left
      msgs.push({ speaker, text, side: key === (firstKey ?? "") && (key || !labelled) ? "me" : "ai", norm: "" });
    } else if (msgs.length && l.trim()) {
      msgs[msgs.length - 1].text += `\n${l.trim()}`;
    }
    lineMsg.push(Math.max(0, msgs.length - 1));
  }
  msgs.forEach((m) => { m.norm = words(m.text).join(" "); });
  return { msgs, lineMsg };
}

/** Which message a finding belongs to. The server sends the line the quote starts on (it knows exactly, it found the quote in
 *  the text); with no line (a quote it could not locate) the page looks for the quote itself, reading {EMAIL}, {PHONE} and
 *  {NUMBER} as "anything". If neither works the finding is not placed, and the page says so. */
export function placeFinding(f: Finding, msgs: Msg[], lineMsg: number[]): number | null {
  if (f.line !== undefined && f.line >= 0 && f.line < lineMsg.length) return lineMsg[f.line];
  const q = words(f.quote);
  if (q.length < 2) return null;
  const re = new RegExp(q.map((w) => (/^\{[a-z]+\}$/.test(w) ? "[a-z0-9' ]+?" : w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))).join(" "));
  const hit = msgs.findIndex((m) => re.test(m.norm));
  return hit >= 0 ? hit : null;
}

