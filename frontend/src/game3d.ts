// The 3D renderers for MAZE and TRAIL (Three.js). Loaded with a dynamic import, so the first page load does not carry it.
// They only draw: the rules, the director and the results stay in games.ts, which also owns the flat fallback.
import {
  AmbientLight, BoxGeometry, Color, ConeGeometry, FogExp2, InstancedMesh, Mesh, MeshStandardMaterial, Object3D,
  PerspectiveCamera, PlaneGeometry, PointLight, Scene, WebGLRenderer,
} from "three";
import type { Cell, Grid } from "./mazecore.ts";

const BG = 0x030503;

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

function makeRenderer(canvas: HTMLCanvasElement, onLost: () => void): WebGLRenderer {
  const r = new WebGLRenderer({ canvas, antialias: false, powerPreference: "low-power" });
  r.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  r.setSize(640, 400, false);
  canvas.addEventListener("webglcontextlost", (ev) => { ev.preventDefault(); onLost(); });
  return r;
}

/** Keep the drawing buffer matched to the CSS width (the height follows the 16:10 ratio). Returns true if it changed. */
function fit(r: WebGLRenderer, cam: PerspectiveCamera, canvas: HTMLCanvasElement): void {
  const w = Math.max(160, Math.round(canvas.clientWidth || 640));
  const h = Math.round(w * 0.625);
  if (canvas.width !== Math.round(w * r.getPixelRatio()) || canvas.height !== Math.round(h * r.getPixelRatio())) {
    r.setSize(w, h, false);
    cam.aspect = w / h;
    cam.updateProjectionMatrix();
  }
}

// ------------------------------------------------------------------ maze, first person
export interface MazeView3D {
  canvas: HTMLCanvasElement;
  /** Where the player stands and which way they face. `dir` counts quarter turns and may be negative or above 3. */
  setView(x: number, y: number, dir: number): void;
  /** Cells whose wall state changed in the shared grid; they slide up or down. */
  sync(changed: ReadonlyArray<readonly [number, number]>): void;
  dispose(): void;
}

export function createMazeView(g: Grid, exit: Cell, onLost: () => void): MazeView3D {
  let dead = false;
  const W = g[0].length, H = g.length, WALL = 1.2;
  const canvas = document.createElement("canvas");
  canvas.className = "mazecanvas";
  canvas.tabIndex = 0;
  canvas.dataset.mode = "3d";
  canvas.setAttribute("aria-label", "maze, first person view");
  const lost = () => { if (!dead) onLost(); };  // closing the view on purpose also "loses" the context; that is not a crash
  const renderer = makeRenderer(canvas, lost);
  const scene = new Scene();
  scene.background = new Color(BG);
  scene.fog = new FogExp2(BG, 0.42);
  const cam = new PerspectiveCamera(72, 16 / 10, 0.05, 40);
  scene.add(cam);

  const wallMat = new MeshStandardMaterial({ color: 0x244d10, roughness: 0.95 });
  const walls = new InstancedMesh(new BoxGeometry(1, WALL, 1), wallMat, W * H);
  const dummy = new Object3D();
  const cur = new Float32Array(W * H), target = new Float32Array(W * H);
  const place = (i: number) => {
    const x = i % W, y = Math.floor(i / W), s = Math.max(cur[i], 0.001);
    dummy.position.set(x, (WALL * s) / 2, y);
    dummy.scale.set(1, s, 1);
    dummy.updateMatrix();
    walls.setMatrixAt(i, dummy.matrix);
  };
  for (let i = 0; i < W * H; i++) { target[i] = g[Math.floor(i / W)][i % W] === 1 ? 1 : 0; cur[i] = target[i]; place(i); }
  walls.instanceMatrix.needsUpdate = true;
  scene.add(walls);

  const floorMat = new MeshStandardMaterial({ color: 0x14290a, roughness: 1 });
  const floor = new Mesh(new PlaneGeometry(W, H), floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(W / 2 - 0.5, 0, H / 2 - 0.5);
  const ceiling = new Mesh(new PlaneGeometry(W, H), floorMat);
  ceiling.rotation.x = Math.PI / 2;
  ceiling.position.set(W / 2 - 0.5, WALL, H / 2 - 0.5);
  scene.add(floor, ceiling, new AmbientLight(0x3a7a1a, 0.35));

  const torch = new PointLight(0xc8ff3a, 4.2, 8, 2);
  torch.position.set(0, 0.1, 0);
  cam.add(torch);
  const exitLight = new PointLight(0xffb000, 5, 7, 2);
  exitLight.position.set(exit.x, 0.6, exit.y);
  const exitMat = new MeshStandardMaterial({ color: 0xffb000, emissive: 0xffb000, emissiveIntensity: 1.4 });
  const exitBox = new Mesh(new BoxGeometry(0.4, 0.4, 0.4), exitMat);
  exitBox.position.set(exit.x, 0.5, exit.y);
  scene.add(exitLight, exitBox);

  let cx = 1, cz = 1, yaw = 0, tx = 1, tz = 1, yawT = 0, last = performance.now(), t = 0, raf = 0;
  const moving = new Set<number>();
  const loop = (now: number) => {
    if (dead) return;
    if (!canvas.isConnected) { dispose(); return; }
    const dt = Math.min(0.05, (now - last) / 1000); last = now; t += dt;
    fit(renderer, cam, canvas);
    const k = Math.min(1, dt * 9);
    cx += (tx - cx) * k; cz += (tz - cz) * k; yaw += (yawT - yaw) * k;
    cam.position.set(cx + 0.3 * Math.sin(yaw), 0.6, cz + 0.3 * Math.cos(yaw));  // stand a little behind the cell centre, so a wall ahead is not point blank
    cam.rotation.y = yaw;
    torch.intensity = 4.2 + 0.5 * Math.sin(t * 2.1) + 0.3 * Math.sin(t * 3.3);  // slow and shallow: nowhere near three flashes a second
    exitLight.intensity = 5 + 2 * Math.sin(t * 1.6);
    exitBox.rotation.y = t * 0.8;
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
    walls.geometry.dispose(); wallMat.dispose(); floor.geometry.dispose(); ceiling.geometry.dispose(); floorMat.dispose();
    exitBox.geometry.dispose(); exitMat.dispose();
    renderer.dispose();
    renderer.forceContextLoss();
  }
  raf = requestAnimationFrame((n) => { last = n; loop(n); });

  return {
    canvas,
    setView(x, y, dir) { tx = x; tz = y; yawT = (-dir * Math.PI) / 2; },
    sync(changed) {
      for (const [x, y] of changed) { const i = y * W + x; target[i] = g[y][x] === 1 ? 1 : 0; moving.add(i); }
    },
    dispose,
  };
}

// ------------------------------------------------------------------ trail, chase camera
export interface TrailState {
  /** The runner's height in flat pixels (0 on the ground, negative in the air). */
  y: number;
  /** Obstacle positions in flat pixels; the runner stands at x = 50. */
  obstacles: ReadonlyArray<{ x: number }>;
  /** Flat pixels per second, and game time in seconds. */
  speed: number;
  t: number;
}
export interface TrailView3D { canvas: HTMLCanvasElement; draw(s: TrailState): void; dispose(): void }

export function createTrailView(onLost: () => void): TrailView3D {
  let dead = false;
  const UNIT = 22, POOL = 8, STRIPES = 14;
  const canvas = document.createElement("canvas");
  canvas.className = "mazecanvas";
  canvas.tabIndex = 0;
  canvas.dataset.mode = "3d";
  canvas.setAttribute("aria-label", "trail, 3D view");
  const lost = () => { if (!dead) onLost(); };
  const renderer = makeRenderer(canvas, lost);
  const scene = new Scene();
  scene.background = new Color(BG);
  scene.fog = new FogExp2(BG, 0.075);
  const cam = new PerspectiveCamera(62, 16 / 10, 0.1, 80);
  cam.position.set(0, 1.5, 4.2);
  cam.lookAt(0, 0.7, -7);

  const floorMat = new MeshStandardMaterial({ color: 0x1b3a0d, roughness: 1 });
  const floor = new Mesh(new PlaneGeometry(9, 70), floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(0, 0, -30);
  const railMat = new MeshStandardMaterial({ color: 0x4f9a22, roughness: 0.9 });
  const railGeo = new BoxGeometry(0.2, 0.5, 70);
  const railL = new Mesh(railGeo, railMat), railR = new Mesh(railGeo, railMat);
  railL.position.set(-2.4, 0.25, -30); railR.position.set(2.4, 0.25, -30);
  const stripeGeo = new BoxGeometry(3.6, 0.02, 0.28);
  const stripeMat = new MeshStandardMaterial({ color: 0x66c22a, emissive: 0x2a5a0c, emissiveIntensity: 0.6 });
  const stripes = Array.from({ length: STRIPES }, () => { const m = new Mesh(stripeGeo, stripeMat); m.position.y = 0.011; scene.add(m); return m; });

  const runnerMat = new MeshStandardMaterial({ color: 0xb6ff00, emissive: 0x6fa000, emissiveIntensity: 0.9 });
  const runner = new Mesh(new BoxGeometry(0.5, 0.8, 0.5), runnerMat);
  const coneMat = new MeshStandardMaterial({ color: 0xff3b3b, emissive: 0x8a1010, emissiveIntensity: 0.9 });
  const coneGeo = new ConeGeometry(0.6, 1.3, 4);
  const cones = Array.from({ length: POOL }, () => { const m = new Mesh(coneGeo, coneMat); m.visible = false; m.position.y = 0.65; scene.add(m); return m; });
  const glow = new PointLight(0xc8ff3a, 30, 22, 2);
  glow.position.set(0, 4, 3);
  scene.add(floor, railL, railR, runner, glow, new AmbientLight(0x4a9a22, 1.6));

  function dispose(): void {
    if (dead) return;
    dead = true;
    for (const o of [floor.geometry, railGeo, stripeGeo, coneGeo, runner.geometry, floorMat, railMat, stripeMat, runnerMat, coneMat]) o.dispose();
    renderer.dispose();
    renderer.forceContextLoss();
  }
  return {
    canvas,
    draw(s) {
      if (dead) return;
      if (!canvas.isConnected) { dispose(); return; }
      fit(renderer, cam, canvas);
      runner.position.set(0, 0.4 + Math.max(0, -s.y) / 60, 0);
      runner.rotation.y = s.t * 0.4;
      const off = (s.t * s.speed) / UNIT;
      stripes.forEach((m, i) => { m.position.z = 4 - ((i * 4 + off) % (STRIPES * 4)); });
      cones.forEach((m, i) => {
        const o = s.obstacles[i];
        m.visible = !!o;
        if (o) { m.position.z = -(o.x - 50) / UNIT; m.rotation.y = s.t * 0.9; }
      });
      renderer.render(scene, cam);
    },
    dispose,
  };
}
