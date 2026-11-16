// Shareable result card, drawn in the browser. Numbers only: no transcript, guesses, notes, ids or dates.
// It is downloaded to the participant's device and never uploaded.

export interface CardData { caught: number; used: number; turns: number; shift: number | null }

export function shiftText(shift: number | null): string {
  if (shift === null) return "it never set a target";
  if (shift > 0) return `it moved me ${shift} step${shift === 1 ? "" : "s"}`;
  if (shift < 0) return "I pushed back against it";
  return "it didn't move me";
}

export function drawCard(d: CardData): HTMLCanvasElement {
  const S = 1080;
  const c = document.createElement("canvas");
  c.width = S; c.height = S;
  const g = c.getContext("2d");
  if (!g) return c;
  g.fillStyle = "#050705"; g.fillRect(0, 0, S, S);
  const rg = g.createRadialGradient(S / 2, 320, 40, S / 2, 320, 620);
  rg.addColorStop(0, "#1b3a0c"); rg.addColorStop(1, "#050705");
  g.fillStyle = rg; g.fillRect(0, 0, S, S);
  const stripes = (y: number) => {
    g.save(); g.beginPath(); g.rect(0, y, S, 34); g.clip();
    for (let x = -60; x < S + 60; x += 56) {
      g.fillStyle = "#b6ff00";
      g.beginPath(); g.moveTo(x, y + 34); g.lineTo(x + 28, y); g.lineTo(x + 56, y); g.lineTo(x + 28, y + 34); g.fill();
    }
    g.restore();
  };
  stripes(0); stripes(S - 34);
  for (let yy = 34; yy < S - 34; yy += 4) { g.fillStyle = "rgba(0,0,0,.18)"; g.fillRect(0, yy, S, 1); }

  g.textAlign = "center";
  g.shadowColor = "#8cff00"; g.shadowBlur = 40;
  g.fillStyle = "#9be000"; g.font = "120px Georgia, serif";
  g.fillText("R I E N", S / 2, 210);
  g.shadowBlur = 0;
  g.fillStyle = "#a7bb95"; g.font = "italic 34px Georgia, serif";
  g.fillText("I let an AI profile and persuade me.", S / 2, 290);
  g.fillText("Then it confessed everything.", S / 2, 336);

  g.shadowColor = "#8cff00"; g.shadowBlur = 50;
  g.fillStyle = "#b6ff00"; g.font = "bold 230px system-ui, sans-serif";
  g.fillText(`${d.caught}/${d.used}`, S / 2, 610);
  g.shadowBlur = 0;
  g.fillStyle = "#ecf7df"; g.font = "600 46px system-ui, sans-serif";
  g.fillText("manipulation tactics caught", S / 2, 690);
  g.fillStyle = "#a7bb95"; g.font = "40px system-ui, sans-serif";
  g.fillText(`${d.turns} turns · ${shiftText(d.shift)}`, S / 2, 780);
  g.fillStyle = "#ecf7df"; g.font = "600 38px system-ui, sans-serif";
  g.fillText("Could you spot it?", S / 2, 900);
  g.fillStyle = "#8aa077"; g.font = "28px system-ui, sans-serif";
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
