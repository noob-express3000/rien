> **Superseded (2026-11-19).** The arcade was removed at the owner's request, so this spec no longer describes the code. It is kept as a record; see `DECISIONS.md` ("Final batch").

# The hunted maze: requirements

Owner, 2026-11-18: "we replace the campaign with a high effort multilevel fps... Make it the only solace from the cheating. But all
the AI should be tortorously good." Then: "the maze needs work. Needs to get bigger, more advanced... Also needs some sort of exit...
Shifting maze with one exit. The fps puts enemies in it. The campaign goes away... do this well coz we need to start touching up
instead of adding."

Scope: the maze becomes the shooter, and the campaign is removed. The other 12 games are not changed.

## R1. One exit
1. Each level is one maze with exactly one exit: a door in the outer wall, as far from the start as the maze allows.
2. The exit is always known: it is drawn on the map from the start, and the top line points to it (bearing and distance).
3. Reaching the exit clears the level. There are no shards or keys.

## R2. Bigger and more advanced
1. Three levels, each bigger than the last: 25×25, 33×33 and 41×41 cells.
2. The mazes have loops and open rooms, so there is more than one way through and room to flank or escape.
3. Everything still works without WebGL or with motion turned off (the flat, top-down view).

## R3. The walls shift, fairly
1. On a fixed timer, some corridors close and some walls open. The cells that will change are shown (on the map, and glowing in
   3D) for 2 s before they move.
2. A shift is random. It is never aimed at the player's route and is not chosen by any model.
3. A shift never seals the player off from the exit, never closes a cell anyone stands on, and never touches the outer wall.

## R4. Hunters, very good and fair (this is the one game that does not cheat)
1. Hunters know only what they perceive:
   - sight: along a straight corridor, up to a range, never through walls;
   - hearing: your shots carry far, your footsteps only a few cells, both measured along the corridors;
   - each other: what one hunter perceives, all of them learn (a shared last-known position).
2. They play well with that knowledge:
   - they chase by the shortest route and split up to come from different sides;
   - one cuts off the route between you and the exit;
   - they step out of your line of fire when you face them;
   - they search where you were last seen.
3. A hunter shoots only along a clear line of sight, after a visible aim (its eye brightens). If you leave the line before it
   fires, it misses.
4. Hunters never read the player's input, position or route unless they perceive it. Tests prove this.
5. Killed hunters come back later, out of the player's sight.

## R5. The player
1. Turn, step, step back and fire (hold to keep walking). There is a fire cooldown. Health is shown as pips. At zero health the
   level restarts with a new maze.
2. Phone (buttons and swipes) and keyboard (arrows or WASD, Space to fire, M for the map).
3. Clearing all three levels unlocks the colour themes (previously unlocked by the campaign).

## R6. Winnable, measured
1. A headless simulation plays every level with a scripted player over many seeds. It reports win rates, and a test keeps every
   level winnable (above a floor).
2. Targets for the scripted player: hard, not hopeless. They are reported in DECISIONS.md.

## R7. Remove the campaign
1. Remove the Seven Rooms, the director's cut, hard mode and the `/v1/games` endpoint that served them. Remove their tests and
   documentation.
2. The reveal and the results say plainly that the maze did not cheat.

## R8. Quality
1. No flashing above 3 per second; every animation respects reduced motion.
2. Unit, property and e2e tests stay green, plus the fit check and the live checks.
