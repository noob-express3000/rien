// What "Ask RIEN about this" sends with a question. The server keeps neither the chat nor the result (Analyse stores nothing), so
// the page sends the chat it analysed and the findings it shows; the server masks them and gives them the same stand-in names as the
// analysis before any model sees them. Only the fields the model needs are sent, and no more than the server accepts.
export interface AskFinding { speaker: string; name: string; quote: string; why: string; other_reading: string }
export interface AskBody { question: string; text: string; findings: AskFinding[] }

export const ASK_MAX_QUESTION = 600;  // the server allows the same
export const ASK_MAX_FINDINGS = 80;
export const ASK_MAX_TEXT = 210_000;

type Shown = { speaker: string; name: string; quote: string; why: string; other_reading: string };

export function askBody(question: string, text: string, findings: readonly Shown[]): AskBody {
  return {
    question: question.trim().slice(0, ASK_MAX_QUESTION),
    text: text.slice(0, ASK_MAX_TEXT),
    findings: findings.slice(0, ASK_MAX_FINDINGS).map((f) => ({
      speaker: f.speaker.slice(0, 60), name: f.name.slice(0, 80), quote: f.quote.slice(0, 400),
      why: f.why.slice(0, 400), other_reading: (f.other_reading ?? "").slice(0, 300),
    })),
  };
}
