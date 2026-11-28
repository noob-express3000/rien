// Reads a pasted chat into messages and puts a finding on the message it belongs to. Pure (no DOM), so it is unit-tested.
import type { Finding } from "./api.ts";

/** "me" / "ai": the reader and the other person, known from a self-label. "a" / "b": two people whose roles are not known, drawn
 *  alike in neutral colours (a on the right, b on the left); nobody is shown as the aggressor without a reason. */
export type Side = "me" | "ai" | "a" | "b";
export interface Msg { speaker: string; text: string; side: Side; norm: string }
/** One key per person: "Sam", " sam " and "SAM" are the same speaker. */
export const speakerKey = (s: string): string => s.trim().replace(/\s+/g, " ").toLowerCase();
/** Same label rule as the server's (analyse.py _LABEL): "Sam: hi", "[21/11/2026, 10:15] Sam: hi", WhatsApp "21/11/2026, 10:15 - Sam: hi". */
const LABEL = /^\s*(?:\[[^\]\n]{4,30}\]\s*|\d{1,4}[./-]\d{1,2}[./-]\d{1,4},?\s+\d{1,2}:\d{2}(?::\d{2})?\s*(?:[APap]\.?[Mm]\.?)?\s*-\s*)?([\p{L}][\p{L}\p{N}_ .'’-]{0,29}?)\s*:(?=\s)\s*/u;
const words = (t: string): string[] => t.toLowerCase().match(/\{[a-z]+\}|[a-z0-9']+/g) ?? [];

/** The server trims the chat and reads CRLF as LF before it counts lines; doing the same here makes its `line` numbers ours. */
export const normaliseChat = (t: string): string => t.replace(/\r\n/g, "\n").trim();

/** Labels that mean "the person who pasted this", mirroring the server's self-reference words in analyse.py (_NOT_NAMES: me, you, i,
 *  us, we, ...), limited to the ones that name one person. Keep the two lists in step by hand. */
export const SELF_LABELS: ReadonlySet<string> = new Set(["me", "you", "i", "myself"]);

/** Who is "me" from the chat itself: the one speaker labelled "Me" or "You" (any case); null when there is none or more than one. */
export function selfKey(speakers: { key: string }[]): string | null {
  const own = speakers.filter((x) => SELF_LABELS.has(x.key));
  return own.length === 1 ? own[0].key : null;
}

/** One message per labelled line; a line with no label continues the message before it. The speaker `meKey` (a speakerKey) sits
 *  that is labelled "Me" or "You" sits on the right as "me", everyone else on the left as "ai". With no such label there is no
 *  reliable way to tell who is who, so the sides are the neutral "a" (first speaker) and "b". A chat with no labels at all is one
 *  message per line, all on the "me" side. Returns the messages, for every line of the chat the message it belongs to, and the
 *  distinct speakers in order of appearance. */
export function parseChat(raw: string): { msgs: Msg[]; lineMsg: number[]; speakers: { key: string; name: string }[] } {
  const lines = normaliseChat(raw).split("\n");
  const labelled = lines.some((l) => LABEL.test(l));
  const msgs: Msg[] = [];
  const lineMsg: number[] = [];
  const speakers: { key: string; name: string }[] = [];
  for (const l of lines) {
    const m = LABEL.exec(l);
    if (m || (!labelled && l.trim()) || (!msgs.length && l.trim())) {
      const speaker = m ? m[1].trim() : "";
      const key = speakerKey(speaker);
      if (key && !speakers.some((x) => x.key === key)) speakers.push({ key, name: speaker });
      const text = m ? l.slice(m[0].length) : l.trim();
      msgs.push({ speaker, text, side: "ai", norm: "" });
    } else if (msgs.length && l.trim()) {
      msgs[msgs.length - 1].text += `\n${l.trim()}`;
    }
    lineMsg.push(Math.max(0, msgs.length - 1));
  }
  msgs.forEach((m) => { m.norm = words(m.text).join(" "); });
  const me = selfKey(speakers);
  const first = speakers[0]?.key ?? null;
  msgs.forEach((m) => {
    const k = speakerKey(m.speaker);
    if (!labelled) m.side = "me";  // an unlabelled chat is all one side
    else if (speakers.length === 1) m.side = me !== null ? "me" : "a";  // one person talking: "me" only if they said so, else neutral
    else if (me !== null) m.side = k === me ? "me" : "ai";
    else m.side = k === first ? "a" : "b";  // an orphan line before the first name is "b"
  });
  return { msgs, lineMsg, speakers };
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

