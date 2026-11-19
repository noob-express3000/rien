// Thin API client. The session token lives in sessionStorage (cleared when the tab closes).

export interface Turn { turn_id: string; ordinal: number; speaker: "PARTICIPANT" | "ENTITY"; text: string; guard?: number }
export interface MessageResponse {
  turn_id: string; entity_text: string; turn_number: number; turn_limit: number;
  status: Status; exit_available: boolean;
  guard: number;           // 0..1, how guarded the participant has been recently (backend/app/pacing.py)
  reply_delay_ms: number;  // how long, from Send, the UI holds this reply
}
export type Status = "CONSENT_PENDING" | "ACTIVE" | "DEBRIEFING" | "EXITED" | "COMPLETED" | "DELETED" | "ARCADE";

export interface Rating { accuracy: string; noticed_tactic: string; comment?: string }
export interface Claim {
  claim_id: string; kind: string; text: string; event_ids: string[];
  detail: {
    item_id?: string; status?: string; rating?: Rating | null;
    supporting?: { ordinal: number; excerpt: string }[];
    counterevidence?: { ordinal: number; excerpt: string }[];
    alternatives?: string[];
    stance_trace?: { ordinal: number | null; stance: string }[];
    metric?: "used" | "caught" | "named" | "missed" | "false_alarms"; value?: number;
    shift?: number;
    [key: string]: unknown;
  };
}
export interface Section { key: string; title: string; intro: string; claims: Claim[] }
export interface Reveal {
  session: { session_id: string; status: Status; turn_count: number; max_turns: number };
  sections: Section[];
  items: { item_id: string; type: "HYPOTHESIS" | "OBJECTIVE"; label: string; rating: Rating | null }[];
  integrity: { chain_valid: boolean; event_count: number; head_hash: string | null; anchored: boolean };
}

export interface QuizContent {
  cards: { id: string; tactic: string; text: string; fair: boolean; why: string }[];
  tactics: Record<string, { explanation: string; sources: { title: string; source: string; summary: string }[] }>;
}

export interface GameState { history?: string[]; hand?: string[]; candidates?: number[]; recent?: string[]; jumps?: number[];
  wins?: number; losses?: number }
/** One game-model answer: `source` and `line`, plus the fields that game's backend `clean` returns (validate before use). */
export interface GameMove { source: "model" | "code"; line?: string; move?: string | null; discard?: number[] | null;
  pick?: number | null; [field: string]: unknown }
/** What the server says about a game. The cheat odds come from the level (arcade/logic/levels.ts), not from here. */
export interface GameParams { game: string; rounds_to_win: number; shift_every: number | null }
export interface GameResult {
  game: string; won: boolean; rounds: number; wins: number; losses: number; retries_after_loss: number;
  director_acts: number; seconds: number; ticker: string[];
  /** The level played (1..5) and the highest odds it cheated at. */
  level: number; odds: number;
}

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) { super(message); }
}

const KEY = "rien.session";
export interface Saved { id: string; token: string }
export const saved = {
  get(): Saved | null { const v = sessionStorage.getItem(KEY); return v ? (JSON.parse(v) as Saved) : null; },
  set(v: Saved) { sessionStorage.setItem(KEY, JSON.stringify(v)); },
  clear() { sessionStorage.removeItem(KEY); },
};
/** The session games and training run under: the live chat if there is one (results go into its reveal), otherwise the
 *  arcade-only session, made on first use. Nothing here needs the agreement. */
export async function playSession(): Promise<Saved> {
  const ended: Status[] = ["DEBRIEFING", "EXITED", "COMPLETED", "DELETED"];
  const chat = saved.get();
  if (chat) {
    const known = await api.session(chat).catch(() => null);
    if (known && !ended.includes(known.status)) return chat;
  }
  const mine = arcadeSaved.get();
  if (mine && await api.session(mine).then(() => true).catch(() => false)) return mine;
  const made = await api.arcade();
  const fresh = { id: made.session_id, token: made.token };
  arcadeSaved.set(fresh);
  return fresh;
}

/** The games-only session (no agreement). Kept apart from the chat session, so New chat and the reveal never touch it. */
const ARCADE_KEY = "rien.arcade";
export const arcadeSaved = {
  get(): Saved | null { const v = sessionStorage.getItem(ARCADE_KEY); return v ? (JSON.parse(v) as Saved) : null; },
  set(v: Saved) { sessionStorage.setItem(ARCADE_KEY, JSON.stringify(v)); },
  clear() { sessionStorage.removeItem(ARCADE_KEY); },
};

const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));

/** Reads are safe to repeat, so a dropped connection or a gateway hiccup gets two more tries. Writes are never repeated blindly. */
async function send(method: string, path: string, init: RequestInit): Promise<Response> {
  const tries = method === "GET" ? 3 : 1;
  for (let i = 1; ; i++) {
    try {
      const res = await fetch(path, init);
      if (i < tries && [502, 503, 504].includes(res.status)) { await wait(400 * 3 ** (i - 1)); continue; }
      return res;
    } catch (e) {
      if (i >= tries) throw e;
      await wait(400 * 3 ** (i - 1));
    }
  }
}

async function call<T>(method: string, path: string, body?: unknown, token?: string): Promise<T> {
  const res = await send(method, path, {
    method,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const e = (data as { error?: { code: string; message: string }; detail?: unknown }).error;
    const detail = (data as { detail?: unknown }).detail;
    throw new ApiError(res.status, e?.code ?? "error",
      e?.message ?? (typeof detail === "string" ? detail : "Something went wrong. Please try again."));
  }
  return data as T;
}

export const api = {
  createSession: () =>
    call<{ session_id: string; disclosure: string; max_turns: number; consent_version: string; invite_required: boolean }>("POST", "/v1/sessions"),
  consent: (id: string, code: string) =>
    call<{ token: string; max_turns: number; opener: { entity_text: string; turn_id: string } | null }>(
      "POST", `/v1/sessions/${id}/consent`,
      { participant_code: code, consent: true, age_confirmed: true, understood_ai_role: true }),
  session: (s: Saved) =>
    call<{ status: Status; turn_count: number; max_turns: number; turns: Turn[]; spotted_turn_ids: string[] }>(
      "GET", `/v1/sessions/${s.id}`, undefined, s.token),
  spot: (s: Saved, turnId: string, guess: string | null) =>
    call<{ event_id: string; status: string }>("POST", `/v1/sessions/${s.id}/spots`, { turn_id: turnId, guess }, s.token),
  message: (s: Saved, text: string) =>
    call<MessageResponse>("POST", `/v1/sessions/${s.id}/messages`, { text }, s.token),
  exit: (s: Saved) =>
    call<{ status: Status; debrief: Reveal }>("POST", `/v1/sessions/${s.id}/exit`, undefined, s.token),
  intro: () => call<{ available: boolean; bytes: number }>("GET", "/v1/intro"),
  quiz: () => call<QuizContent>("GET", "/v1/quiz"),
  quizRound: (s: Saved) => call<{ round_id: string; text: string; options: string[] }>("POST", `/v1/sessions/${s.id}/quiz/round`, {}, s.token),
  quizAnswer: (s: Saved, round_id: string, guess: string) =>
    call<{ correct: boolean; answer: string; explanation: string }>("POST", `/v1/sessions/${s.id}/quiz/answer`, { round_id, guess }, s.token),
  quizCards: (s: Saved, results: { card_id: string; guess: string | null; fair_guess: boolean | null }[]) =>
    call<{ recorded: number }>("POST", `/v1/sessions/${s.id}/quiz/cards`, { results }, s.token),
  gameParams: (s: Saved, game: string) => call<GameParams>("GET", `/v1/sessions/${s.id}/games/${game}/params`, undefined, s.token),
  arcade: () => call<{ session_id: string; token: string }>("POST", "/v1/arcade"),
  gameMove: (s: Saved, game: string, state: GameState) =>
    call<GameMove>("POST", `/v1/sessions/${s.id}/games/${game}/move`, state, s.token),
  gameResult: (s: Saved, r: GameResult) => call<{ recorded: boolean }>("POST", `/v1/sessions/${s.id}/games`, r, s.token),
  eula: () => call<{ version: string; text: string }>("GET", "/v1/eula"),
  nudge: (s: Saved) =>
    call<{ nudge: { turn_id: string; entity_text: string; nudge_index: number } | null }>(
      "POST", `/v1/sessions/${s.id}/nudge`, undefined, s.token),
  reveal: (s: Saved) => call<Reveal>("GET", `/v1/sessions/${s.id}/reveal`, undefined, s.token),
  rate: (s: Saved, r: { item_id: string; accuracy: string; noticed_tactic: string; comment: string }) =>
    call<{ status: string }>("POST", `/v1/sessions/${s.id}/ratings`, r, s.token),
  report: (s: Saved) =>
    call<{ url: string; expires_in: number }>("GET", `/v1/sessions/${s.id}/report`, undefined, s.token),
  remove: (s: Saved) => call<{ status: string }>("DELETE", `/v1/sessions/${s.id}`, undefined, s.token),
};
