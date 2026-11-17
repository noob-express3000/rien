// The 3D maze (Three.js). Loaded with a dynamic import, so the first page load does not carry it. It only draws: the rules,
// the director and the results stay in games.ts, which also owns the flat fallback.
import {
  AmbientLight, BoxGeometry, CanvasTexture, Color, FogExp2, InstancedMesh, Mesh, MeshBasicMaterial, MeshStandardMaterial,
  NearestFilter, Object3D, OctahedronGeometry, PerspectiveCamera, PlaneGeometry, PointLight, RepeatWrapping, Scene, SRGBColorSpace,
  WebGLRenderer,
} from "three";
import type { Cell, Grid } from "./logic/mazecore.ts";

const BG = 0x030503;
const AMBER = 0xffb000, RED = 0xff3b3b, SHARD = 0xd4ff4a;

/** A small drawn texture: a base colour with a line pattern, so surfaces read as surfaces instead of flat green. */
function lined(base: string, line: string, kind: "panel" | "grid", repeat: [number, number] = [1, 1]): CanvasTexture {
  const c = document.createElement("canvas");
  c.width = c.height = 64;
  const g = c.getContext("2d") as CanvasRenderingContext2D;
  g.fillStyle = base; g.fillRect(0, 0, 64, 64);
  g.strokeStyle = line; g.lineWidth = 2;
  if (kind === "grid") { g.strokeRect(1, 1, 62, 62); }
  else {  // a wall panel: a frame, a seam, and faint scanlines
    g.strokeRect(2, 2, 60, 60);
    g.beginPath(); g.moveTo(2, 40); g.lineTo(62, 40); g.stroke();
    g.globalAlpha = 0.1;
    for (let y = 0; y < 64; y += 4) { g.beginPath(); g.moveTo(0, y); g.lineTo(64, y); g.stroke(); }
  }
  const tex = new CanvasTexture(c);
  tex.colorSpace = SRGBColorSpace;
  tex.magFilter = NearestFilter;  // keep it chunky, like the rest of the screen
  tex.wrapS = tex.wrapT = RepeatWrapping;
  tex.repeat.set(...repeat);
  return tex;
}

let webgl: boolean | null = null;
/** True when this browser can make a WebGL context at all. Checked once. */
export function webglAvailable(): boolean {
  if (webgl === null) {
    try {
      const c = document.createElement("canvas");
      webgl = !!(c.getContext("webgl2") ?? c.getContext("webgl"));
    } catch { webgl = false; }
  }
  return webgl;
}

/** Keep the drawing buffer matched to the element's size: it fills the screen, so both width and height follow CSS. */
function fit(r: WebGLRenderer, cam: PerspectiveCamera, canvas: HTMLCanvasElement): void {
  const w = Math.max(160, Math.round(canvas.clientWidth || 640));
  const h = Math.max(120, Math.round(canvas.clientHeight || w * 0.625));
  const pr = r.getPixelRatio();
  if (canvas.width !== Math.round(w * pr) || canvas.height !== Math.round(h * pr)) {
    r.setSize(w, h, false);
    cam.aspect = w / h;
    // a steady sideways view whatever the screen shape: aim for 80 degrees across, but never stretch taller than 100 degrees
    // (a phone held upright would otherwise see a narrow slot that is mostly wall)
    const want = (2 * Math.atan(Math.tan((80 * Math.PI) / 360) / cam.aspect) * 180) / Math.PI;
    cam.fov = Math.min(100, Math.max(60, want));
    cam.updateProjectionMatrix();
  }
}

export interface MazeView3D {
  canvas: HTMLCanvasElement;
  /** Where the player stands and which way they face. `dir` counts quarter turns and may be negative or above 3. */
  setView(x: number, y: number, dir: number): void;
  /** Cells whose wall state changed in the shared grid; they slide up or down. */
  sync(changed: ReadonlyArray<readonly [number, number]>): void;
  /** The shards still on the floor. */
  setShards(cells: ReadonlyArray<Cell>): void;
  /** The exit is red and dark until every shard is collected. */
  setExitOpen(open: boolean): void;
  /** A footprint on a cell you have stood on. */
  crumb(x: number, y: number): void;
  /** Light a route on the floor (a ping); an empty list clears it. */
  highlight(cells: ReadonlyArray<readonly [number, number]>): void;
  dispose(): void;
}

export function createMazeView(g: Grid, exit: Cell, onLost: () => void): MazeView3D {
  let dead = false;
  const W = g[0].length, H = g.length, WALL = 1.2, N = W * H;
  const canvas = document.createElement("canvas");
  canvas.className = "mazecanvas";
  canvas.tabIndex = 0;
  canvas.dataset.mode = "3d";
  canvas.setAttribute("aria-label", "maze, first person view");
  canvas.addEventListener("webglcontextlost", (ev) => { ev.preventDefault(); if (!dead) onLost(); });  // closing on purpose is not a crash
  const renderer = new WebGLRenderer({ canvas, antialias: false, powerPreference: "low-power" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  const scene = new Scene();
  scene.background = new Color(BG);
  scene.fog = new FogExp2(BG, 0.42);
  const cam = new PerspectiveCamera(72, 16 / 10, 0.05, 40);
  scene.add(cam);
  const dummy = new Object3D();
  const owned: Array<{ dispose(): void }> = [];  // everything to release on dispose
  const own = <T extends { dispose(): void }>(x: T): T => { owned.push(x); return x; };

  // walls: one instanced box per cell, scaled to nothing when open, so a shift can slide one up or down
  const wallTex = own(lined("#16300b", "#3c7a1b", "panel"));
  const walls = new InstancedMesh(own(new BoxGeometry(1, WALL, 1)), own(new MeshStandardMaterial({ map: wallTex, roughness: 0.95 })), N);
  const cur = new Float32Array(N), target = new Float32Array(N);
  const place = (i: number) => {
    const x = i % W, y = Math.floor(i / W), s = Math.max(cur[i], 0.001);
    dummy.position.set(x, (WALL * s) / 2, y);
    dummy.scale.set(1, s, 1);
    dummy.updateMatrix();
    walls.setMatrixAt(i, dummy.matrix);
  };
  for (let i = 0; i < N; i++) { target[i] = g[Math.floor(i / W)][i % W] === 1 ? 1 : 0; cur[i] = target[i]; place(i); }
  walls.instanceMatrix.needsUpdate = true;

  const floorTex = own(lined("#0b1806", "#2e6a14", "grid", [W, H]));
  const floor = new Mesh(own(new PlaneGeometry(W, H)), own(new MeshStandardMaterial({ map: floorTex, roughness: 1 })));
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(W / 2 - 0.5, 0, H / 2 - 0.5);
  const ceiling = new Mesh(own(new PlaneGeometry(W, H)), own(new MeshStandardMaterial({ color: 0x050a03, roughness: 1 })));
  ceiling.rotation.x = Math.PI / 2;
  ceiling.position.set(W / 2 - 0.5, WALL, H / 2 - 0.5);

  // floor marks: footprints where you have been, and a brighter path when you ping
  const plate = own(new PlaneGeometry(0.34, 0.34));
  plate.rotateX(-Math.PI / 2);
  const marks = (color: number, opacity: number) => {
    const m = new InstancedMesh(plate, own(new MeshBasicMaterial({ color, transparent: true, opacity })), N);
    dummy.scale.set(0, 0, 0); dummy.updateMatrix();
    for (let i = 0; i < N; i++) m.setMatrixAt(i, dummy.matrix);
    m.instanceMatrix.needsUpdate = true;
    return m;
  };
  const crumbs = marks(0x6fbf2a, 0.45), pings = marks(AMBER, 0.9);
  const setMark = (m: InstancedMesh, x: number, y: number, on: boolean, h: number) => {
    dummy.position.set(x, h, y); dummy.scale.setScalar(on ? 1 : 0); dummy.updateMatrix();
    m.setMatrixAt(y * W + x, dummy.matrix); m.instanceMatrix.needsUpdate = true;
  };

  const torch = new PointLight(0xc8ff3a, 4.2, 8, 2);
  torch.position.set(0, 0.1, 0);
  cam.add(torch);
  const exitLight = new PointLight(RED, 3, 6, 2);
  exitLight.position.set(exit.x, 0.6, exit.y);
  const exitMat = own(new MeshStandardMaterial({ color: RED, emissive: RED, emissiveIntensity: 0.6 }));
  const exitBox = new Mesh(own(new BoxGeometry(0.4, 0.4, 0.4)), exitMat);
  exitBox.position.set(exit.x, 0.5, exit.y);
  let exitOpen = false;

  const shardGeo = own(new OctahedronGeometry(0.16));
  const shardMat = own(new MeshStandardMaterial({ color: SHARD, emissive: SHARD, emissiveIntensity: 1.2 }));
  let shardMeshes: Mesh[] = [];

  scene.add(walls, floor, ceiling, crumbs, pings, exitLight, exitBox, new AmbientLight(0x3a7a1a, 0.35));

  let cx = 1, cz = 1, yaw = 0, tx = 1, tz = 1, yawT = 0, last = performance.now(), t = 0, raf = 0;
  const moving = new Set<number>();
  const loop = (now: number) => {
    if (dead) return;
    if (!canvas.isConnected) { dispose(); return; }
    const dt = Math.min(0.05, (now - last) / 1000); last = now; t += dt;
    fit(renderer, cam, canvas);
    const k = Math.min(1, dt * 9);
    cx += (tx - cx) * k; cz += (tz - cz) * k; yaw += (yawT - yaw) * k;
    cam.position.set(cx + 0.42 * Math.sin(yaw), 0.6, cz + 0.42 * Math.cos(yaw));  // behind centre: a wall ahead is not point blank
    cam.rotation.y = yaw;
    torch.intensity = 4.2 + 0.5 * Math.sin(t * 2.1) + 0.3 * Math.sin(t * 3.3);  // slow and shallow: nowhere near three flashes a second
    exitLight.intensity = (exitOpen ? 5 : 2.5) + 1.5 * Math.sin(t * 1.6);
    exitBox.rotation.y = t * 0.8;
    shardMeshes.forEach((m, i) => { m.rotation.y = t * 1.4 + i; m.position.y = 0.42 + 0.06 * Math.sin(t * 2 + i); });
    if (moving.size) {
      for (const i of [...moving]) {
        const d = target[i] - cur[i];
        if (Math.abs(d) < 0.02) { cur[i] = target[i]; moving.delete(i); } else cur[i] += Math.sign(d) * dt * 3.2;
        place(i);
      }
      walls.instanceMatrix.needsUpdate = true;
    }
    renderer.render(scene, cam);
    raf = requestAnimationFrame(loop);
  };
  function dispose(): void {
    if (dead) return;
    dead = true;
    cancelAnimationFrame(raf);
    owned.forEach((o) => o.dispose());
    renderer.dispose();
    renderer.forceContextLoss();
  }
  raf = requestAnimationFrame((n) => { last = n; loop(n); });

  let lit: ReadonlyArray<readonly [number, number]> = [];
  return {
    canvas,
    setView(x, y, dir) { tx = x; tz = y; yawT = (-dir * Math.PI) / 2; },
    sync(changed) {
      for (const [x, y] of changed) { const i = y * W + x; target[i] = g[y][x] === 1 ? 1 : 0; moving.add(i); }
    },
    setShards(cells) {
      shardMeshes.forEach((m) => scene.remove(m));
      shardMeshes = cells.map((c) => { const m = new Mesh(shardGeo, shardMat); m.position.set(c.x, 0.42, c.y); scene.add(m); return m; });
    },
    setExitOpen(open) {
      exitOpen = open;
      const c = open ? AMBER : RED;
      exitMat.color.setHex(c); exitMat.emissive.setHex(c); exitMat.emissiveIntensity = open ? 1.4 : 0.6;
      exitLight.color.setHex(c);
    },
    crumb(x, y) { setMark(crumbs, x, y, true, 0.012); },
    highlight(cells) {
      for (const [x, y] of lit) setMark(pings, x, y, false, 0.02);
      lit = cells;
      for (const [x, y] of cells) setMark(pings, x, y, true, 0.02);
    },
    dispose,
  };
}
