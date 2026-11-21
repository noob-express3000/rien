# Intro video: "It is already watching" (brief)

Replaces the Dr. Nefarious intro (`dr-nefarious-intro.md`). That one was horror-comedy and landscape-only; on a phone it played as a
thin strip and the laugh-and-cough gag undercut Rien. This one is dread, not jokes, and is composed to work in any shape.

## The idea in one line
A dark room, one old CRT switching itself on, and the slow certainty that it was looking at you before you looked at it.
It ends by pushing into the screen, so the cut to Rien's own CRT boot screen feels like falling into it.

## Colour
Near-black, cold and desaturated: blue-grey moonlight, grey static, deep shadow. **One** colour is allowed to be warm: a single
small red light, used once, late. That red is Rien's colour (`#ef4a50`), so the first time the visitor sees it, it already means
"it". No green, no other accents, no theme colours.

## Shot list (8 to 10 seconds)
| Time | Picture | Sound |
|---|---|---|
| 0.0 | Black. A slow breath that is not quite human. | Sub-bass drone fades in, barely audible. |
| 1.0 | Pitch-dark room, rain-streaked window, cold light. An old CRT on a desk, off. Nothing moves. Very slow push-in. | Rain on glass. Room tone. |
| 3.0 | The CRT clicks on by itself. Grey static, too bright for the room. | A hard relay click, then static hiss. |
| 4.5 | In the static, faint shapes almost form, like a face that will not quite resolve. The camera keeps creeping closer. | Static thins; under it, a whisper too low to make out. |
| 6.0 | In the dark glass, for one frame, the reflection shows someone standing behind the camera. Cut back: nobody there. | The drone stops dead. Silence. |
| 7.0 | Centre of the screen: one small red point of light opens, like an eye, and holds. | One low heartbeat-like thud. |
| 8.0 | Fast push into the red point; it fills the frame; cut to black. | Static surge, then nothing. |
| (8.5) | The app's own boot screen follows. | The existing boot beeps. |

No text, no logo, no words spoken clearly. The title belongs to the boot screen, so one video serves every future project.

## Video prompt (paste into the generator)
Most generators make 5 to 10 second clips; if yours stops short, make shots 1 to 4 and 5 to 8 as two clips and cut them together.

> Cinematic horror, near-black and desaturated. A pitch-dark empty room at night, cold blue-grey moonlight through a rain-streaked
> window. An old CRT monitor sits on a desk, switched off. Extremely slow push-in. The CRT turns on by itself, flooding the dark with
> flickering grey static; faint shapes almost form in the noise, like a face that never resolves. For a single frame the dark glass
> reflects a tall figure standing behind the camera, then it is gone. A single small red light opens in the centre of the screen,
> like an eye, and holds. The camera rushes into the red light until it fills the frame, then cut to black. Analogue grain, scan
> lines, shallow depth of field, slow and still, oppressive silence. Keep every important element in the centre of the frame.

**Avoid (negative prompt):** text, letters, subtitles, logos, watermarks, bright colours, green, neon, jump-scare faces, gore,
blood, monsters, cartoon style, comedy, fast cutting, camera shake, people in full view.

**Aspect:** generate 16:9, but keep the CRT and the red light inside the centre square, so the same file can be cropped to a
phone's portrait screen without losing anything. If the tool offers 9:16 too, make both.

## Sound (ElevenLabs, when the credits reset on the 26th)
Sound effects, one prompt each:
1. "Deep sub-bass horror drone, slowly swelling, almost inaudible at first", 8 s
2. "Rain against a window in a silent dark room, close and quiet", 8 s loop
3. "Old CRT television switching on: loud relay click, then bright static hiss", 2 s
4. "Unintelligible low whisper buried under static, unsettling", 2 s
5. "Single deep muffled heartbeat thud, cinematic", 1 s
6. "Short violent static surge cut to dead silence", 1 s

No voice line. If you want one, keep it to two quiet words at the red light ("found you" or "hello again"), in a designed voice,
never a cloned one.

## Technical constraints
- Under **3 MB** or the site skips it (the server caps responses at about 6 MB): 720p, 8 to 10 s, H.264, about 2 Mbps.
- Put the sound in the video file, or hand me the clips and I will mix them in.
- Drop it at `frontend/public/intro.mp4` (or send it and I will). It plays once per session, has SKIP, and never plays for
  visitors who set "reduced motion".
- On phones the current player shows the video at its own shape (a strip). When the file exists I will switch the player to fill
  the screen and crop to the centre, which is why the centre square matters.
