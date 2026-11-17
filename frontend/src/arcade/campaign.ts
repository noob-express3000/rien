// The Seven Rooms: the arcade's campaign. Seven games in order, each opened by one line from Rien. Losing never ends the run:
// you retry the room, and the director cheats less each time (the server softens the odds from your recorded grit). Between
// rooms, a case file of how you PLAY, from your moves only; at the end, how every room cheated. Progress lives in this browser.
import "./campaign.css";
import { api } from "../api";
import { el } from "../dom";
import { openHome, shellWith } from "../frame";
import { sound } from "../sound";
import { gameView } from "./index";
import type { Run } from "./kit";

interface Room { id: string; name: string; line: string }
export const ROOMS: Room[] = [
  { id: "rps", name: "THE CHOICE", line: "Choose. I am watching how." },
  { id: "mimic", name: "THE CHESTS", line: "One of these is hungry. I know your hand." },
  { id: "codebreaker", name: "THE CODE", line: "I keep a code. I keep it close." },
  { id: "battleship", name: "THE FLEET", line: "Find my ships. They hear you coming." },
  { id: "maze", name: "THE WALLS", line: "The walls work for me." },
  { id: "auction", name: "THE PRIZE", line: "One prize. Two payers. Bid." },
  { id: "splitsteal", name: "THE TRUST", line: "Six rooms. I know you now. Trust me." },
];

const KEY = "rien.campaign";
interface Progress { room: number; habits: Record<string, string[]>; tries: Record<string, number>; done: boolean; hard: boolean }
const blank = (): Progress => ({ room: 0, habits: {}, tries: {}, done: false, hard: false });
function load(): Progress {
  try { return { ...blank(), ...(JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<Progress>) }; } catch { return blank(); }
}
const save = (p: Progress) => localStorage.setItem(KEY, JSON.stringify(p));
/** True once the seven rooms have been cleared: unlocks the colour themes, the director's cut and hard mode. */
export const campaignDone = (): boolean => load().done;

let how: Record<string, string> | null = null;  // how each game cheated, from the server (the same text the reveal uses)
async function cheats(): Promise<Record<string, string>> {
  if (!how) {
    try { how = Object.fromEntries((await api.games()).games.map((g) => [g.id, g.how_it_cheated])); } catch { how = {}; }
  }
  return how;
}

const back = () => el("button", { class: "ghost small", type: "button", onclick: () => openHome("ARCADE") }, "‹ ARCADE");

/** The campaign home: the seven rooms, which are cleared, and the door to the next one. */
export function campaignView(): void {
  const p = load();
  const list = el("ol", { class: "rooms" }, ...ROOMS.map((r, i) => {
    const state = i < p.room || p.done ? "cleared" : i === p.room ? "next" : "locked";
    return el("li", { class: `room ${state}` }, el("span", { class: "room-n" }, String(i + 1)),
      el("span", { class: "room-name" }, r.name),
      el("span", { class: "room-state" }, state === "cleared" ? "CLEARED" : state === "next" ? "NEXT" : ""));
  }));
  const go = el("button", { class: "primary cta wide", type: "button", onclick: () => enter(p.done ? 0 : p.room) },
    p.done ? "RUN IT AGAIN" : p.room === 0 ? "ENTER" : "CONTINUE");
  const extras: HTMLElement[] = [];
  if (p.room > 0 || p.done) extras.push(el("button", { class: "ghost wide", type: "button", onclick: () => void caseFile() }, "CASE FILE"));
  if (p.done) {
    extras.push(el("button", { class: "ghost wide", type: "button", onclick: () => void directorsCut() }, "DIRECTOR'S CUT"));
    const hard = el("button", { class: "ghost wide", type: "button", "aria-pressed": String(p.hard) }, p.hard ? "HARD MODE: ON" : "HARD MODE: OFF");
    hard.addEventListener("click", () => { const q = load(); q.hard = !q.hard; save(q); campaignView(); });
    extras.push(hard);
  }
  if (p.room > 0 && !p.done) {
    extras.push(el("button", { class: "ghost wide", type: "button", onclick: () => {
      if (confirm("Start the seven rooms over? Your case file goes too.")) { save({ ...blank(), hard: load().hard }); campaignView(); }
    } }, "START OVER"));
  }
  const body = shellWith({ left: back() }, el("h2", { class: "camp-title" }, "THE SEVEN ROOMS"),
    el("p", { class: "k" }, "Seven games. Losing never ends it: you retry the room. It cheats less each time."), list,
    el("div", { class: "camp-actions" }, go, ...extras));
  body.classList.add("camp");
}

/** A room's door: its number, its name, one line from Rien. Then the game, with the campaign's own end buttons. */
function enter(i: number): void {
  const r = ROOMS[i];
  const p = load();
  if (i === ROOMS.length - 1 && Object.keys(p.habits).length) return finaleDoor(i);
  door(i, el("p", { class: "door-line" }, r.line));
}

function door(i: number, ...extra: HTMLElement[]): void {
  const r = ROOMS[i];
  sound.sting();
  shellWith({ left: el("button", { class: "ghost small", type: "button", onclick: campaignView }, "‹ ROOMS") },
    el("div", { class: "door" }, el("p", { class: "door-n" }, `ROOM ${i + 1} OF ${ROOMS.length}`), el("h2", {}, r.name), ...extra,
      el("button", { class: "primary cta", type: "button", onclick: () => void play(i) }, "OPEN")));
}

/** The last room opens with Rien reading your case file back to you: what it learned, from your play only. */
function finaleDoor(i: number): void {
  const lines = Object.values(load().habits).flat().slice(0, 4);
  door(i, el("p", { class: "door-line" }, ROOMS[i].line),
    el("ul", { class: "door-file" }, ...lines.map((l) => el("li", {}, `${l}.`))));
}

function play(i: number): Promise<void> {
  const r = ROOMS[i];
  const p = load();
  p.tries[r.id] = (p.tries[r.id] ?? 0) + 1;
  save(p);
  return gameView(r.id, {
    quick: true,
    harder: p.hard ? 1.5 : 1,
    hooks: {
      back: campaignView,
      again: () => void play(i),
      onEnd: (won: boolean, run: Run) => {
        const q = load();
        const tries = q.tries[r.id] ?? 1;
        const lines = [...run.habits];
        if (tries > 1) lines.push(`Came back ${tries - 1} time${tries === 2 ? "" : "s"} for ${r.name.toLowerCase()}`);
        if (run.retries > 0) lines.push(`Kept playing after losing, ${run.retries} time${run.retries === 1 ? "" : "s"}`);
        if (won) {
          q.habits[r.id] = lines.slice(0, 3);
          if (i === q.room) q.room = Math.min(ROOMS.length, i + 1);
          if (i === ROOMS.length - 1) q.done = true;
        }
        save(q);
      },
      endButtons: (won: boolean) => won
        ? [el("button", { class: "primary", type: "button", onclick: () => void cleared(i) }, i === ROOMS.length - 1 ? "OUT" : "NEXT ROOM")]
        : [el("button", { class: "primary", type: "button", onclick: () => void play(i) }, "RETRY"),
           el("button", { class: "ghost small", type: "button", onclick: campaignView }, "‹ ROOMS")],
    },
  });
}

/** Between rooms: what this room did to you, and what it noted about how you play. */
async function cleared(i: number): Promise<void> {
  const r = ROOMS[i];
  const notes = load().habits[r.id] ?? [];
  const text = (await cheats())[r.id] ?? "";
  const last = i === ROOMS.length - 1;
  sound.stamp();
  shellWith({ left: el("button", { class: "ghost small", type: "button", onclick: campaignView }, "‹ ROOMS") },
    el("div", { class: "door" }, el("p", { class: "door-n" }, `ROOM ${i + 1} CLEARED`), el("h2", {}, last ? "YOU GOT OUT" : r.name),
      el("div", { class: "file" }, el("p", { class: "file-h" }, "NOTED"),
        el("ul", {}, ...(notes.length ? notes : ["Nothing worth noting"]).map((n) => el("li", {}, `${n}.`)))),
      text ? el("div", { class: "file" }, el("p", { class: "file-h" }, "HOW IT CHEATED"), el("p", {}, text)) : null,
      last ? el("p", { class: "k" }, "Unlocked: colour themes (SYSTEM in the drawer), the director's cut, hard mode.") : null,
      el("button", { class: "primary cta", type: "button", onclick: () => (last ? campaignView() : enter(i + 1)) },
        last ? "BACK TO THE ROOMS" : "NEXT ROOM")));
}

/** Everything noted so far, room by room. About play only. */
async function caseFile(): Promise<void> {
  const p = load();
  shellWith({ left: el("button", { class: "ghost small", type: "button", onclick: campaignView }, "‹ ROOMS") },
    el("h2", {}, "CASE FILE"), el("p", { class: "k" }, "What it noted about how you play. Nothing else."),
    ...ROOMS.filter((r) => p.habits[r.id]).map((r) => el("div", { class: "file" }, el("p", { class: "file-h" }, r.name),
      el("ul", {}, ...(p.habits[r.id].length ? p.habits[r.id] : ["Nothing worth noting"]).map((n) => el("li", {}, `${n}.`))))));
}

/** After the last room: how every room cheated. */
async function directorsCut(): Promise<void> {
  const text = await cheats();
  shellWith({ left: el("button", { class: "ghost small", type: "button", onclick: campaignView }, "‹ ROOMS") },
    el("h2", {}, "DIRECTOR'S CUT"), el("p", { class: "k" }, "How each room worked against you."),
    ...ROOMS.map((r, i) => el("div", { class: "file" }, el("p", { class: "file-h" }, `${i + 1}. ${r.name}`), el("p", {}, text[r.id] ?? ""))));
}
