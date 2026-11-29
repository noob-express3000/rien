// What "Ask RIEN about this" sends with a question. The server keeps neither the chat nor the result (Analyse stores nothing), so
// the page sends the chat it analysed and the findings it shows; the server masks them and gives them the same stand-in names as the
// analysis before any model sees them. The same goes for the thread: the server keeps no earlier question or answer, so the page
// sends back the last few turns of this thread with each new question, and the server masks them again. Only the fields the model needs are sent, and no more than the server accepts.
export interface AskFinding { speaker: string; name: string; quote: string; why: string; other_reading: string }
export interface AskTurn { role: "you" | "rien"; text: string }
export interface AskBody { question: string; text: string; findings: AskFinding[]; history: AskTurn[] }

export const ASK_MAX_QUESTION = 600;  // the server allows the same
export const ASK_MAX_FINDINGS = 80;
export const ASK_MAX_TEXT = 210_000;
export const ASK_MAX_HISTORY = 8;   // four question/answer pairs, the most the server accepts
export const ASK_MAX_TURN = 1200;

type Shown = { speaker: string; name: string; quote: string; why: string; other_reading: string };

export function askBody(question: string, text: string, findings: readonly Shown[], history: readonly AskTurn[] = []): AskBody {
  return {
    question: question.trim().slice(0, ASK_MAX_QUESTION),
    text: text.slice(0, ASK_MAX_TEXT),
    findings: findings.slice(0, ASK_MAX_FINDINGS).map((f) => ({
      speaker: f.speaker.slice(0, 60), name: f.name.slice(0, 80), quote: f.quote.slice(0, 400),
      why: f.why.slice(0, 400), other_reading: (f.other_reading ?? "").slice(0, 300),
    })),
    history: history.slice(-ASK_MAX_HISTORY).map((t) => ({ role: t.role, text: t.text.slice(0, ASK_MAX_TURN) })),
  };
}
