// Thin API client. The session tokens live in localStorage, so they survive the browser discarding a backgrounded tab (Android
// Chrome does); an older value in sessionStorage is moved across on first read. Erasing the chat clears them.

export interface Turn { turn_id: string; ordinal: number; speaker: "PARTICIPANT" | "ENTITY"; text: string; guard?: number }
export interface MessageResponse {
  turn_id: string; entity_text: string; turn_number: number; turn_limit: number;
  status: Status; exit_available: boolean;
  guard: number;           // 0..1, how guarded the participant has been recently (backend/app/pacing.py)
  reply_delay_ms: number;  // how long, from Send, the UI holds this reply
}
export type Status = "CONSENT_PENDING" | "ACTIVE" | "DEBRIEFING" | "EXITED" | "COMPLETED" | "DELETED" | "STUDY";

export interface Rating { accuracy: string; noticed_tactic: string; comment?: string }
export interface Claim {
  claim_id: string; kind: string; text: string; event_ids: string[];
  detail: {
    item_id?: string; status?: string; rating?: Rating | null;
    list_title?: string; list?: string[];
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
  session: { session_id: string; status: Status; turn_count: number; max_turns: number; started_at?: string;
    data_retention_until?: string; model_region?: string; consent_version?: string };
  sections: Section[];
  items: { item_id: string; type: "HYPOTHESIS" | "OBJECTIVE"; label: string; rating: Rating | null }[];
  integrity: { chain_valid: boolean; event_count: number; head_hash: string | null; anchored: boolean };
}

/** One Study topic: what it is, an example, how it is used on people, how to notice it. Library.json's own topics fill
 *  every field; a tactic topic (study.ts's topics()) is synthesised from quiz.tactics and leaves `example` empty. */
export interface LibraryTopic {
  id: string; group: string; title: string; summary: string; example: string; exploited: string; spot: string;
  /** strong | mixed | weak: some famous findings did not replicate, and the library says so */
  evidence: string;
  sources: { title: string; source: string }[];
  /** A specific, real video for this topic, if one has been checked and added (knowledge/library.json). Shown as a
   *  plain link, never an embed: an embedded player would phone home to its host on every Study visit, a third-party
   *  data flow the EULA does not disclose. */
  video_url?: string;
}
export interface QuizContent {
  cards: { id: string; tactic: string; text: string; fair: boolean; why: string }[];
  tactics: Record<string, { explanation: string; example: string; move: string; avoid: string; signals: string;
    sources: { title: string; source: string; summary: string }[] }>;
  library?: LibraryTopic[];
}
/** One exchange with the Study tutor. The tutor keeps nothing: the browser sends the last few exchanges each time. */
export interface TutorTurn { role: "you" | "rien"; text: string }
export interface Finding { quote: string; speaker: string; label: string; name: string; why: string; other_reading: string; pos?: number; line?: number }
export interface SpeakerRow { speaker: string; total: number; labels: { label: string; name: string; count: number }[] }
export interface Analysis {
  summary: string; findings: Finding[]; masked: boolean;
  patterns?: string[]; by_speaker?: SpeakerRow[]; parts?: number; read?: number; checked?: number;
}
export interface AnalysisJob { job_id: string; status: string; parts: number; units: number }
export interface AnalysisStatus { status: "PENDING" | "DONE" | "FAILED"; progress?: { done: number; total: number } | null; result?: Analysis; error?: string }

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string) { super(message); }
}

import { stored, type Saved } from "./storage.ts";
import type { AskBody } from "./askpayload.ts";
export type { Saved };
const KEY = "rien.session";
export const saved = stored(KEY);
/** The invite code, entered once at the end of the agreement and kept in this browser. It opens the chat, Study and Analyse. */
const CODE_KEY = "rien.code";
export const invite = {
  get(): string { return localStorage.getItem(CODE_KEY) ?? ""; },
  set(code: string) { localStorage.setItem(CODE_KEY, code); },
  clear() { localStorage.removeItem(CODE_KEY); },
};

/**
 * The session Study runs under: a study-only session (no agreement, no chat), made on first use and kept in this browser. It is
 * checked with the server once per page load, not on every screen, so moving around Study costs no extra round trip.
 */
let studyChecked = false;
export async function studySession(): Promise<Saved> {
  const mine = studySaved.get();
  if (mine && (studyChecked || await api.session(mine).then(() => true).catch(() => false))) { studyChecked = true; return mine; }
  const made = await api.study(invite.get());
  const fresh = { id: made.session_id, token: made.token };
  studySaved.set(fresh);
  studyChecked = true;
  return fresh;
}

/** The study-only session. Kept apart from the chat session, so a new chat and the reveal never touch it. */
const STUDY_KEY = "rien.study";
const studyStore = stored(STUDY_KEY);
const studySaved = { get: studyStore.get, set: studyStore.set, clear() { studyStore.clear(); studyChecked = false; } };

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

/** The page's own build (its script's hashed name). The server says which build it serves; when they differ, the page is from
 *  before a deploy and main.ts offers a reload. Never reloads by itself: a half-typed message must not be lost. */
const OWN_BUILD = (document.querySelector('script[type="module"][src*="assets/index-"]') as HTMLScriptElement | null)
  ?.src.match(/index-[\w-]+\.js/)?.[0] ?? "";
let staleSaid = false;
function checkBuild(res: Response): void {
  const served = res.headers.get("X-Rien-Build");
  if (staleSaid || !OWN_BUILD || !served || served === OWN_BUILD) return;
  staleSaid = true;
  if (sessionStorage.getItem("rien.reloaded-for") === served) return;  // a reload already tried for this build: never loop
  window.dispatchEvent(new CustomEvent("rien:stale", { detail: served }));
}

async function call<T>(method: string, path: string, body?: unknown, token?: string): Promise<T> {
  const res = await send(method, path, {
    method,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  checkBuild(res);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const e = (data as { error?: { code: string; message: string }; detail?: unknown }).error;
    const detail = (data as { detail?: unknown }).detail;
    throw new ApiError(res.status, e?.code ?? "error",
      e?.message ?? (typeof detail === "string" ? detail : "Something went wrong. Please try again."));
  }
  return data as T;
}

/** A turn the server runs in the background: send, then ask for the result about once a second. A server that answers at once (the
 *  original mode) still works: the reply is in the first response. The reply is shown at the later of "ready" and "held". */
async function message(s: Saved, text: string): Promise<MessageResponse> {
  const id = (crypto.randomUUID?.() ?? `t${Date.now()}${Math.random().toString(36).slice(2)}`).replace(/[^A-Za-z0-9_-]/g, "");
  const first = await call<MessageResponse | { turn_id: string; status: string }>(
    "POST", `/v1/sessions/${s.id}/messages`, { text, client_turn_id: id }, s.token);
  if ("entity_text" in first) return first;
  const started = Date.now();
  for (;;) {
    await wait(900);
    const t = await call<{ status: string; result?: MessageResponse & { error?: { code: string; message: string } } }>(
      "GET", `/v1/sessions/${s.id}/turns/${id}`, undefined, s.token);
    if (t.status === "DONE" && t.result) return t.result;
    if (t.status === "DISCARDED") throw new ApiError(409, "discarded", "The chat had already ended.");
    if (t.status === "FAILED") {
      const e = t.result?.error;
      throw new ApiError(500, e?.code ?? "turn_failed", e?.message ?? "Something went wrong with that reply. Please try again.");
    }
    if (Date.now() - started > 90_000) throw new ApiError(504, "turn_timeout", "That reply is taking too long. Please try again.");
  }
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
  message,
  exit: (s: Saved) =>
    call<{ status: Status; debrief: Reveal }>("POST", `/v1/sessions/${s.id}/exit`, undefined, s.token),
  intro: () => call<{ available: boolean; bytes: number }>("GET", "/v1/intro"),
  quiz: () => call<QuizContent>("GET", "/v1/quiz"),
  quizRound: (s: Saved) => call<{ round_id: string; text: string; options: string[] }>("POST", `/v1/sessions/${s.id}/quiz/round`, {}, s.token),
  quizAnswer: (s: Saved, round_id: string, guess: string) =>
    call<{ correct: boolean; answer: string; explanation: string }>("POST", `/v1/sessions/${s.id}/quiz/answer`, { round_id, guess }, s.token),
  quizCards: (s: Saved, results: { card_id: string; guess: string | null; fair_guess: boolean | null }[]) =>
    call<{ recorded: number }>("POST", `/v1/sessions/${s.id}/quiz/cards`, { results }, s.token),
  study: (code: string) => call<{ session_id: string; token: string }>("POST", "/v1/study", { code }),
  access: (code: string) => call<{ ok: boolean }>("POST", "/v1/access", { code }),
  analyse: (s: Saved, text: string) => call<AnalysisJob>("POST", `/v1/sessions/${s.id}/analyse`, { text }, s.token),
  analysis: (s: Saved, jobId: string) => call<AnalysisStatus>("GET", `/v1/sessions/${s.id}/analyse/${jobId}`, undefined, s.token),
  /** "Ask RIEN about this": one question about the analysis on screen. Nothing is kept: the chat and findings go with each question. */
  analyseAsk: (s: Saved, jobId: string, body: AskBody) =>
    call<{ text: string }>("POST", `/v1/sessions/${s.id}/analyse/${jobId}/ask`, body, s.token),
  tutor: (s: Saved, text: string, history: TutorTurn[]) =>
    call<{ text: string; topics: string[] }>("POST", `/v1/sessions/${s.id}/tutor`, { text, history }, s.token),
  lesson: (s: Saved) => call<{ text: string; topic: string }>("POST", `/v1/sessions/${s.id}/lesson`, {}, s.token),
  eula: () => call<{ version: string; text: string; invite_required?: boolean }>("GET", "/v1/eula"),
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
