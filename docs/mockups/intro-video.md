# Intro video: Dr. Nefarious, no green (brief)

Back to the Dr. Nefarious intro (`dr-nefarious-intro.md`) with two changes: **no green anywhere**, and prompts written so a weak video
model cannot misread them. Lighting is near-black with cold white lightning; the only colour is a dim red glow from the CRT, Rien's red
(`#ef4a50`).

## How to use these prompts
- Make **three separate clips**, one per prompt below. Do not paste them as one prompt: models merge the actions and get them wrong.
- Paste each prompt exactly. The doctor's description is identical in every clip on purpose, so he looks like the same man.
- Put the "Must not" list in the tool's negative-prompt box if it has one; otherwise leave it at the end of the prompt.
- Generate 16:9. Everything important is in the centre of the frame, so the video can also be cropped to a phone screen.
- Join the clips in any editor (or send them to me), add the sound, and add the title card in the edit, not in the video.

## The doctor (used word for word in every clip)
A tall thin man in his sixties with wild white hair, round brass goggles pushed up on his forehead, a long stained white lab coat
and black rubber gloves.

---

## Clip 1: the reveal (5 seconds)
```
SETTING: A dark old laboratory at night. A wooden workbench with glass flasks, coiled cables and one old CRT monitor. Stone walls.
LIGHTING: Almost completely dark. The only light comes from a single bright white lightning flash through a window on the left, and a dim red glow from the CRT screen. No other colours.
SUBJECT: A tall thin man in his sixties with wild white hair, round brass goggles pushed up on his forehead, a long stained white lab coat and black rubber gloves. He stands behind the workbench, facing the camera, in the centre of the frame.
CAMERA: Fixed on a tripod. Medium shot, the man visible from the waist up. The camera does not move.
ACTION: Seconds 0 to 1: darkness, the man is a black silhouette. Second 1: one lightning flash lights the whole room for half a second. Seconds 2 to 5: the man slowly raises both arms above his head, palms open.
STYLE: Black-and-white horror film from the 1930s, film grain, high contrast, deep shadows. The red CRT glow is the only colour in the image.
MUST NOT: green, neon, blue tint, text, letters, logos, extra people, the camera moving, the man walking, cartoon style.
```

## Clip 2: the laugh and the cough (5 seconds)
```
SETTING: The same dark old laboratory at night. A wooden workbench with glass flasks, coiled cables and one old CRT monitor. Stone walls.
LIGHTING: Almost completely dark. Dim red glow from the CRT screen lights the man from below. No other colours.
SUBJECT: A tall thin man in his sixties with wild white hair, round brass goggles pushed up on his forehead, a long stained white lab coat and black rubber gloves. He stands behind the workbench, facing the camera, in the centre of the frame, arms raised.
CAMERA: Fixed on a tripod. Medium shot, the man visible from the waist up. The camera does not move.
ACTION: Seconds 0 to 2: he throws his head back and laughs with his mouth wide open, arms still raised. Seconds 2 to 4: he stops laughing, bends forward and coughs hard, one hand on the workbench. Seconds 4 to 5: he straightens up and pushes his goggles back into place with one finger.
STYLE: Black-and-white horror film from the 1930s, film grain, high contrast, deep shadows. The red CRT glow is the only colour in the image.
MUST NOT: green, neon, blue tint, text, letters, logos, extra people, the camera moving, the man walking, cartoon style, smoke covering his face.
```

## Clip 3: into the screen (3 seconds)
```
SETTING: Close-up of an old CRT monitor on a wooden workbench in a dark laboratory.
LIGHTING: Darkness. The CRT screen glows dim red with flickering static. No other colours.
SUBJECT: The CRT screen only. No person in the shot.
CAMERA: Starts as a close-up of the screen and pushes straight forward into the centre of the screen until the red static fills the whole frame. Smooth, steady movement.
ACTION: Seconds 0 to 2: the camera pushes in toward the red static. Seconds 2 to 3: the red static fills the frame, then the image cuts to black.
STYLE: Black-and-white horror film from the 1930s, film grain, high contrast. The red screen is the only colour in the image.
MUST NOT: green, neon, blue tint, text, letters, logos, faces in the static, people, cartoon style.
```

---

## Title card (added in the edit, not generated)
Over the last frame of clip 3, before the cut to black: **DR. NEFARIOUS PRESENTS: RIEN**, white, in a plain serif, centred, 1 second.
Later projects change only this line ("EXPERIMENT No. 00X: NAME").

## Sound
Unchanged from `dr-nefarious-intro.md`: the voice lines ("Finally... the machine learns to persuade.", the laugh, the cough, "...Ahem.
Experiment number one."), thunder, lab ambience and the title hit. Line them up with the clips: thunder on clip 1's flash, the line
as his arms rise, laugh and cough on clip 2, "Experiment number one" as he fixes his goggles, the title hit on the card.

## Technical constraints
- All three clips together: about 13 seconds. Final file under **3 MB** or the site skips it (720p, H.264, about 1.8 Mbps).
- Drop it at `frontend/public/intro.mp4` or send it to me. It plays once per session, has SKIP, and never plays for visitors who set
  "reduced motion". When the file exists I will make the player fill a phone screen and crop to the centre.
