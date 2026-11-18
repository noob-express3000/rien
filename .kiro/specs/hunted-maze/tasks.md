# The hunted maze: tasks

- [x] 1. Maze rules: loops (`braid`), rooms, one door on the far side (`borderExit`), fair shifts (`planShift`, `applyShift`), typed distances (R1, R2, R3)
- [x] 2. Hunters and world (`logic/hunt.ts`): perception, shared knowledge, cutter, ambushers, flanking, dodging, search, aimed shots, respawn (R4, R5)
- [x] 3. Scripted player and win-rate simulation (`logic/huntsim.ts`); tuned to 64% / 33% / 16% for the bot (R6)
- [x] 4. Tests (`logic/hunt.test.ts`): one door, connectivity, shift safety, announced shifts, fairness, physical rules, shooting, compass, win-rate floors
- [x] 5. 3D view: hunters with lit eyes that ignore fog, aim colour, door frame and glow, shift warning, muzzle flare; checked in a test page (R4, R8)
- [x] 6. Game screen: real-time clock, controls, health, door compass, aim warning, retry a level, flat view (R5)
- [x] 7. Remove the campaign, director's cut, hard mode, `/v1/games`, habits, the maze's game model; themes unlocked by the maze; reveal says it did not cheat (R7)
- [x] 8. e2e, phone tour, docs (R8)
