// The 3D maze (Three.js). Loaded with a dynamic import, so the first page load does not carry it. It only draws: the rules and
// the hunters live in logic/hunt.ts, and games/maze.ts owns the flat fallback. Nothing here flashes: every change of light
// eases in and out, well under three changes a second.
import {
  AmbientLight, BoxGeometry, CanvasTexture, Color, CylinderGeometry, FogExp2, Group, InstancedMesh, Mesh, MeshBasicMaterial,
  MeshStandardMaterial, NearestFilter, Object3D, PerspectiveCamera, PlaneGeometry, PointLight, RepeatWrapping, Scene,
  SphereGeometry, SRGBColorSpace, WebGLRenderer,
} from "three";
import type { Cell, Grid } from "./logic/mazecore.ts";

const BG = 0x030503;
const AMBER = 0xffb340, RED = 0xff3b3b;

/** A small drawn texture: a base colour with a line pattern, so surfaces read as surfaces instead of flat colour. */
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
    const want = (2 * Math.atan(Math.tan((80 * Math.PI) / 360) / cam.aspect) * 180) / Math.PI;
    cam.fov = Math.min(100, Math.max(60, want));
    cam.updateProjectionMatrix();
  }
}

/** One hunter as the view needs it: where it is, whether it is up, and how far through its aim it is (0 = not aiming, 1 = firing). */
export interface HunterView { id: number; x: number; y: number; alive: boolean; aim: number }

export interface MazeView3D {
  canvas: HTMLCanvasElement;
  /** Where the player stands and which way they face. `dir` counts quarter turns and may be negative or above 3. */
  setView(x: number, y: number, dir: number): void;
  /** Cells whose wall state changed in the shared grid; they slide up or down. */
  sync(changed: ReadonlyArray<readonly [number, number]>): void;
  /** Cells about to change (a shift is coming): they glow amber until `warn([])` or the shift. */
  warn(cells: ReadonlyArray<readonly [number, number]>): void;
  /** The hunters, every frame. Their eyes are lit and are not hidden by the fog: if one can see you, you can see it. */
  setHunters(hs: ReadonlyArray<HunterView>): void;
  /** A hunter took a hit: it pales for a moment. */
  hit(id: number): void;
  /** You fired: the torch swells briefly. */
  muzzle(): void;
  /** A footprint on a cell you have stood on. */
  crumb(x: number, y: number): void;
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
  scene.fog = new FogExp2(BG, 0.3);
  const cam = new PerspectiveCamera(72, 16 / 10, 0.05, 60);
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

  // footprints where you have been
  const plate = own(new PlaneGeometry(0.34, 0.34));
  plate.rotateX(-Math.PI / 2);
  const crumbs = new InstancedMesh(plate, own(new MeshBasicMaterial({ color: 0x6fbf2a, transparent: true, opacity: 0.4 })), N);
  dummy.scale.set(0, 0, 0); dummy.updateMatrix();
  for (let i = 0; i < N; i++) crumbs.setMatrixAt(i, dummy.matrix);
  crumbs.instanceMatrix.needsUpdate = true;

  // a coming shift: a translucent amber box on each cell that will change, breathing slowly
  const warnMat = own(new MeshBasicMaterial({ color: AMBER, transparent: true, opacity: 0.25, depthWrite: false }));
  const warnBoxes = new InstancedMesh(own(new BoxGeometry(1.02, WALL + 0.02, 1.02)), warnMat, 64);
  warnBoxes.count = 0;

  // the door: a frame in the outer wall, lit amber, and a glowing doorway that the fog does not swallow
  const door = new Group();
  const frameMat = own(new MeshStandardMaterial({ color: 0x2a1e08, emissive: AMBER, emissiveIntensity: 0.25 }));
  const post = own(new BoxGeometry(0.12, WALL, 0.12));
  const lintel = own(new BoxGeometry(1, 0.14, 0.14));
  const sideways = exit.x === 0 || exit.x === W - 1;  // the door faces east-west when it is in a side wall
  for (const s of [-0.45, 0.45]) {
    const m = new Mesh(post, frameMat);
    m.position.set(sideways ? 0 : s, WALL / 2, sideways ? s : 0);
    door.add(m);
  }
  const top = new Mesh(lintel, frameMat);
  top.position.set(0, WALL - 0.07, 0);
  if (sideways) top.rotation.y = Math.PI / 2;
  door.add(top);
  const glowMat = own(new MeshBasicMaterial({ color: AMBER, transparent: true, opacity: 0.55, fog: false, depthWrite: false }));
  const glow = new Mesh(own(new PlaneGeometry(0.9, WALL - 0.16)), glowMat);
  glow.position.set(0, (WALL - 0.16) / 2, 0);
  if (sideways) glow.rotation.y = Math.PI / 2;
  door.add(glow);
  door.position.set(exit.x, 0, exit.y);
  const doorLight = new PointLight(AMBER, 4, 7, 2);
  doorLight.position.set(exit.x, 0.6, exit.y);

  // hunters: a dark column with one lit eye. The eye is amber, warms to red as it aims, and ignores the fog.
  const bodyGeo = own(new CylinderGeometry(0.16, 0.24, 0.9, 6));
  const eyeGeo = own(new SphereGeometry(0.1, 12, 10));
  const haloGeo = own(new SphereGeometry(0.26, 12, 10));  // a soft glow, so the eye still reads far down a corridor
  interface HM { group: Group; body: MeshStandardMaterial; eye: MeshBasicMaterial; halo: MeshBasicMaterial; x: number; z: number; tx: number; tz: number; pale: number; aim: number }
  const hunters = new Map<number, HM>();
  const hunterMesh = (id: number, x: number, y: number): HM => {
    const body = own(new MeshStandardMaterial({ color: 0x15171a, roughness: 0.6, emissive: 0x000000 }));
    const eye = own(new MeshBasicMaterial({ color: AMBER, fog: false }));
    const group = new Group();
    const b = new Mesh(bodyGeo, body); b.position.y = 0.45;
    // the eye sits on the face that turns toward you (+z after lookAt), not inside the column
    const e = new Mesh(eyeGeo, eye); e.position.set(0, 0.7, 0.2);
    const halo = own(new MeshBasicMaterial({ color: AMBER, fog: false, transparent: true, opacity: 0.22, depthWrite: false }));
    e.add(new Mesh(haloGeo, halo));
    group.add(b, e);
    group.position.set(x, 0, y);
    scene.add(group);
    const h: HM = { group, body, eye, halo, x, z: y, tx: x, tz: y, pale: 0, aim: 0 };
    hunters.set(id, h);
    return h;
  };
  const amberC = new Color(AMBER), redC = new Color(RED);

  const torch = new PointLight(0xc8ff3a, 4.2, 9, 2);
  torch.position.set(0, 0.1, 0);
  cam.add(torch);
  let flare = 0;

  scene.add(walls, floor, ceiling, crumbs, warnBoxes, door, doorLight, new AmbientLight(0x3a7a1a, 0.35));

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
    flare = Math.max(0, flare - dt * 5);
    torch.intensity = 4.2 + 0.4 * Math.sin(t * 2.1) + 3 * flare;  // slow and shallow; a shot swells it and it eases back
    doorLight.intensity = 3.5 + 1.2 * Math.sin(t * 1.4);
    glowMat.opacity = 0.45 + 0.12 * Math.sin(t * 1.4);
    warnMat.opacity = 0.18 + 0.12 * Math.sin(t * 3);  // about one breath every two seconds
    const hk = Math.min(1, dt * 10);
    for (const h of hunters.values()) {
      h.x += (h.tx - h.x) * hk; h.z += (h.tz - h.z) * hk;
      h.group.position.set(h.x, 0, h.z);
      h.group.lookAt(cam.position.x, 0, cam.position.z);
      h.pale = Math.max(0, h.pale - dt * 3);
      h.body.emissive.setRGB(0.1 + h.pale * 0.6, 0.07 + h.pale * 0.6, 0.02 + h.pale * 0.6);  // a faint amber edge, so its shape reads in the dark
      h.eye.color.copy(amberC).lerp(redC, h.aim);
      h.halo.color.copy(h.eye.color);
      const s = 1 + h.aim * 0.6;
      (h.group.children[1] as Mesh).scale.setScalar(s);
    }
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

  return {
    canvas,
    setView(x, y, dir) { tx = x; tz = y; yawT = (-dir * Math.PI) / 2; },
    sync(changed) {
      for (const [x, y] of changed) { const i = y * W + x; target[i] = g[y][x] === 1 ? 1 : 0; moving.add(i); }
    },
    warn(cells) {
      warnBoxes.count = Math.min(64, cells.length);
      cells.slice(0, 64).forEach(([x, y], i) => { dummy.position.set(x, WALL / 2, y); dummy.scale.set(1, 1, 1); dummy.updateMatrix(); warnBoxes.setMatrixAt(i, dummy.matrix); });
      warnBoxes.instanceMatrix.needsUpdate = true;
    },
    setHunters(hs) {
      for (const v of hs) {
        const h = hunters.get(v.id) ?? hunterMesh(v.id, v.x, v.y);
        if (!h.group.visible && v.alive) { h.x = v.x; h.z = v.y; }  // back from the dead: appear, do not glide
        h.group.visible = v.alive;
        h.tx = v.x; h.tz = v.y; h.aim = v.aim;
      }
    },
    hit(id) { const h = hunters.get(id); if (h) h.pale = 1; },
    muzzle() { flare = 1; },
    crumb(x, y) {
      dummy.position.set(x, 0.012, y); dummy.scale.setScalar(1); dummy.updateMatrix();
      crumbs.setMatrixAt(y * W + x, dummy.matrix); crumbs.instanceMatrix.needsUpdate = true;
    },
    dispose,
  };
}
