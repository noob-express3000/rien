// Evil battleship. You shoot at Rien's grid; when it cheats it re-places its unsunk ships to somewhere that still matches every
// hit and miss you have seen (rules and proof in ../logic/battleship.ts). Hits, misses and sunk ships are drawn with CSS.
import { el } from "../../dom";
import { sound } from "../../sound";
import { FLEET, N, SHOT_LIMIT, newBoard, shoot, won as allSunk } from "../logic/battleship.ts";
import type { GameDef, Run } from "../kit";
import "./battleship.css";

function start(run: Run): void {
  const board = newBoard();
  let shots = 0, done = false;
  const left = el("span", { class: "pill" });
  const fleet = el("span", { class: "bs-fleet", "aria-label": "Fleet" });
  const hud = el("div", { class: "hud" }, left, fleet);
  const status = el("p", { class: "versus", "aria-live": "polite" }, "Find the fleet.");

  // One drawn block per ship cell; a sunk ship fills in.
  const drawFleet = () => fleet.replaceChildren(...board.ships.map((s) =>
    el("span", { class: `bs-ship${s.sunk ? " down" : ""}`, "aria-label": `ship of ${s.size}${s.sunk ? ", sunk" : ""}` },
      ...Array.from({ length: s.size }, () => el("i")))));
  const limit = run.rule.limit ?? SHOT_LIMIT;
  run.lead = () => board.ships.filter((s) => s.sunk).length;  // every ship you sink makes it cheat harder
  const drawLeft = () => { left.textContent = `SHOTS ${limit - shots}`; };

  const cells: HTMLButtonElement[] = [];
  const grid = el("div", { class: "bs-grid", role: "grid", "aria-label": `${N} by ${N} grid` });
  for (let c = 0; c < N * N; c++) {
    const b = el("button", { class: "bs-cell", type: "button", "aria-label": `row ${Math.floor(c / N) + 1}, column ${(c % N) + 1}` });
    b.addEventListener("click", () => fire(c));
    cells.push(b);
    grid.append(b);
  }

  function fire(c: number): void {
    if (done || board.shots.has(c)) return;
    sound.click();
    shots += 1;
    const r = shoot(board, c, () => run.cheats());
    const cell = cells[c];
    cell.classList.add(r.hit ? "hit" : "miss");
    cell.setAttribute("aria-label", `${cell.getAttribute("aria-label")}, ${r.hit ? "hit" : "miss"}`);
    if (r.sunk) {
      for (const s of r.sunk.cells) { cells[s].classList.remove("hit"); cells[s].classList.add("sunk"); }
      status.textContent = `Sunk a ship of ${r.sunk.size}.`;
    } else status.textContent = r.hit ? "Hit." : "Miss.";
    drawFleet(); drawLeft();
    if (allSunk(board)) finish(true);
    else if (shots >= limit) finish(false);
  }

  function finish(w: boolean): void {
    done = true;
    grid.classList.add("over");
    if (!w) for (const s of board.ships) if (!s.sunk) for (const c of s.cells) if (!board.shots.has(c)) cells[c].classList.add("show");  // where they ended up
    run.round(w);
    run.end(w, w ? "Fleet sunk. You win." : "Out of shots. It wins.");
  }

  drawFleet(); drawLeft();
  run.play(hud, el("div", { class: "bs-stage" }, grid, status));
}

export const GAME: GameDef = {
  id: "battleship", title: "BATTLESHIP", goal: `Sink its ${FLEET.length} ships. It may not stay put.`, order: 50, start,
  ruleText: (r) => `${r.limit ?? SHOT_LIMIT} shots.`,
};
