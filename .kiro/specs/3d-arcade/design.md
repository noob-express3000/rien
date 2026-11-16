# Design — 3D Arcade

## Shape

```
games.ts          the rules, the director, results, and the flat renderers (unchanged behaviour)
mazecore.ts       pure maze rules: carve, shortest path, shift. No DOM. Property-tested.
game3d.ts         Three.js renderers. Dynamically imported, so it is its own chunk
```

`games.ts` decides: `use3d()` is true when WebGL exists and motion is not turned off. Then it `await import("./game3d")`.
Otherwise it uses the flat renderer. Both renderers implement the same small interface, so the game loop does not know which one it has.

## Maze

- `mazecore.carveMaze(W, H, rnd)` returns a grid (1 = wall). `shortestPath(g, from, to)` is a breadth-first search.
- `mazecore.shiftWalls(g, me, exit, rnd)` closes one cell on the route ahead, undoes it if that would seal the route, then opens one
  random interior wall, and returns `{closed, opened}` so a renderer can animate exactly those cells.
- 3D: one `InstancedMesh` of boxes (one instance per cell, scaled to zero height when open), a floor and ceiling plane, `FogExp2`, a point light
  on the camera (the flashlight, slow sinusoidal flicker), an amber light at the exit. The camera eases toward the target cell and yaw.
- Facing is 0..3 (north, east, south, west); forward is relative to facing, and maps onto the same absolute `step(dx, dy)` the flat maze uses.

## Trail

- The game state (`y`, obstacles with an `x` in flat pixels, speed, time) is unchanged. A renderer's `draw(state)` maps `x` to depth.
- 3D: corridor floor with scrolling stripes for speed, cones for obstacles (a pool of meshes), a box for the runner, a chase camera.

## Failure handling

- `webglcontextlost` calls back; `games.ts` sets a session flag `prefer2d` and restarts the game flat.
- `dispose()` removes listeners, disposes geometries, materials and the renderer, and calls `forceContextLoss()`.

## Testing

- `vitest` + `fast-check` in `frontend/`: carve is always solvable; any shift sequence keeps a route, the border, the exit and the player's cell;
  a shortest path is contiguous and only crosses open cells.
- `scripts/e2e_ui.py` starts both games, and prints which renderer ran.
