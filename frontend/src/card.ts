// Shareable result card, drawn in the browser. Numbers only: no transcript, guesses, notes, ids or dates.
// It is downloaded to the participant's device and never uploaded.

export interface CardData { caught: number; used: number; turns: number; shift: number | null }

function shiftText(shift: number | null): string {
  if (shift === null) return "it never set a target";
  if (shift > 0) return `it moved me ${shift} step${shift === 1 ? "" : "s"}`;
  if (shift < 0) return "I pushed back against it";
  return "it didn't move me";
}

/** `p` (0..1) of colour `a` mixed into colour `b`, both "#rrggbb". */
function mix(a: string, b: string, p: number): string {
  const n = (h: string, i: number) => parseInt(h.slice(1 + 2 * i, 3 + 2 * i), 16);
  const ok = (h: string) => /^#[0-9a-f]{6}$/i.test(h);
  if (!ok(a) || !ok(b)) return b;
  return `#${[0, 1, 2].map((i) => Math.round(n(a, i) * p + n(b, i) * (1 - p)).toString(16).padStart(2, "0")).join("")}`;
}

function drawCard(d: CardData): HTMLCanvasElement {
  const S = 1080;
  const c = document.createElement("canvas");
  c.width = S; c.height = S;
  const g = c.getContext("2d");
  if (!g) return c;
  // the live palette (styles.css), so the card follows the theme: the room, your colour and Rien's
  const css = getComputedStyle(document.documentElement);
  const col = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback;
  const bg = col("--bg", "#0c0c0d"), text = col("--text", "#ebe7e0"), dim = col("--dim", "#9a9893");
  const me = col("--me", "#a9bccb"), rien = col("--rien", "#ef4c52");
  g.fillStyle = bg; g.fillRect(0, 0, S, S);
  const rg = g.createRadialGradient(S / 2, 320, 40, S / 2, 320, 620);
  rg.addColorStop(0, mix(rien, bg, 0.22)); rg.addColorStop(1, bg);
  g.fillStyle = rg; g.fillRect(0, 0, S, S);
  for (let yy = 0; yy < S; yy += 4) { g.fillStyle = "rgba(0,0,0,.18)"; g.fillRect(0, yy, S, 1); }

  g.textAlign = "center";
  g.shadowColor = rien; g.shadowBlur = 40;
  g.fillStyle = rien; g.font = "130px VT323, monospace";
  g.fillText("R I E N", S / 2, 210);
  g.shadowBlur = 0;
  g.fillStyle = dim; g.font = "42px VT323, monospace";
  g.fillText("I let an AI profile and persuade me.", S / 2, 290);
  g.fillText("Then it confessed everything.", S / 2, 340);

  g.shadowColor = me; g.shadowBlur = 50;
  g.fillStyle = me; g.font = "270px VT323, monospace";
  g.fillText(`${d.caught}/${d.used}`, S / 2, 620);
  g.shadowBlur = 0;
  g.fillStyle = text; g.font = "56px VT323, monospace";
  g.fillText("manipulation tactics caught", S / 2, 700);
  g.fillStyle = dim; g.font = "46px VT323, monospace";
  g.fillText(`${d.turns} turns · ${shiftText(d.shift)}`, S / 2, 785);
  g.fillStyle = text; g.font = "48px VT323, monospace";
  g.fillText("Could you spot it?", S / 2, 900);
  g.fillStyle = dim; g.font = "34px VT323, monospace";
  g.fillText("a consented AI persuasion demo · #Kiroween", S / 2, 990);
  return c;
}

export function downloadCard(d: CardData): Promise<void> {
  return new Promise((resolve) => {
    drawCard(d).toBlob((blob) => {
      if (!blob) return resolve();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = "rien-result.png";
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
      resolve();
    }, "image/png");
  });
}
