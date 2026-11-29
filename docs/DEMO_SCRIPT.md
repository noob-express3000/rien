# Demo script (target 2:40, hard limit under 3:00)

Record on the deployed site (`https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com/`), no invite code needed.
Timestamps are a guide for the final edit, not a recording contract — **record each segment below as its own
separate clip**, not as one continuous take. On older hardware, screen capture competes with the browser for the
same CPU; splitting the recording into short, independent segments means a stutter or a flub costs you one retake,
not the whole demo, and you can re-encode/trim each piece on its own rather than fighting a huge file.

## Recording setup, once, before segment 1

- **Resolution**: capture at 1280×720, not your screen's native resolution if it's higher. 720p is genuinely enough
  for a hackathon demo video and cuts encoding load substantially.
- **Close everything else** — every other tab, especially anything with its own video/audio, competes for the same
  CPU as the recorder and the browser.
- **Turn on Reduced Motion** in the site's own menu (independent of the OS setting) before recording — one less
  thing competing for frames while the recorder runs.
- **Tool**: OBS Studio (free), set to a simple/fast encoder preset, recording to a local file rather than streaming.
  If OBS itself is too heavy for the machine, fall back to the browser's own tab-capture, or record the laptop
  screen with a phone camera — lower quality, but reliable, and this project was built from a phone anyway.
- **Narration**: if the laptop's mic is weak, record each segment silently (screen only) and narrate over it
  afterward as a separate audio pass. Much easier to redo one flubbed line this way than to redo a whole screen
  capture because of it.
- **Dry run every segment once, unrecorded, before the real take** — replies take 5 to 10 seconds; know where the
  waits are before the camera's rolling.

## Segments (record each as its own file)

| # | Time budget | Shot | Say (draft, in your words) |
|---|---|---|---|
| 1 | 0:00–0:15 | The Dr. Nefarious intro video (black-and-white, one red CRT glow, no cuts) | No narration — let it play. It's the cold open. Capture this one directly from the video file if that's easier than re-triggering it live (`frontend/public/intro.mp4`), since it's identical either way. |
| 2 | 0:15–0:28 | EULA: scroll past the jokes, land on "WHAT ACTUALLY HAPPENS," tick the boxes, consent screen | "Under the jokes, this is the literal, binding text the system records you as agreeing to: it says exactly what the AI will do before it does it." |
| 3 | 0:28–1:10 | Chat: type an opinion you hold (food or sport — nothing about health, money, law or politics on camera). Show a delayed reply, the typing caret, one idle follow-up if one arrives | "It reads how I write, keeps competing guesses about me, and pushes back — on purpose, sometimes after a deliberate pause. That pause is itself a tactic, and it's disclosed." |
| 4 | 1:10–1:22 | Tap Exit | "Exit is always on screen and it never slows down, guilts, or argues with you about leaving." |
| 5 | 1:22–2:05 | Reveal: the centered score page first, then page through — observations, rejected guesses, the tactic chips, the delays, a safety intervention if one fired | "Everything it saw and every guess it made, including the ones it threw out, each one tied to the exact moment it happened." |
| 6 | 2:05–2:25 | Study: open a lesson, ask the tutor one question, then the timed quiz (let one 10-second countdown run on camera) | "Same AI, persuasion switched off. Here it teaches the tactic it just used on me, and the quiz is timed, so I can't sit and deliberate my way to a score that doesn't reflect what I actually noticed in the moment." |
| 7 | 2:25–2:40 | Phone shot: the same chat/reveal flow on a phone, then a quick cut to a terminal showing the safety hook firing on a save, and `DECISIONS.md`'s entry count | "Nearly all of this, including this demo, was built and tested from a phone, over a web session, with Kiro doing the actual typing. Every decision is in a log you can read: what changed, what was rejected, and why." |
| 8 | 2:40–2:50 | Title card: repo URL, live URL | (text on screen only, no narration needed) |

Segment 7's phone shot doesn't need the laptop at all — record it on the phone itself, which sidesteps the weak-
laptop problem entirely for that one piece.

## Assembling the segments

Once all 8 clips exist, a simple cuts-only edit (no transitions needed — hard cuts read as fine for a technical
demo) in any lightweight editor stitches them in order. If the laptop struggles even with final assembly/export,
this is the one place worth using a web-based editor or asking a friend's machine to do the final render — the
segments themselves are the hard part to get right; the final concatenation is comparatively cheap.

## Notes

- Use an opinion that is genuinely harmless on camera (food or sport). Do not use health, money, or politics in the
  recorded chat.
- Do not claim real-participant results anywhere in the voiceover. Say "tested with simulated personas," because
  that's what's actually been run (`docs/sim/`) — no real-participant study exists yet.
- State plainly that the models are Kimi K2.5 (writer), GLM 4.7 (backup writer, and the board/candidate reader),
  and gpt-oss-120b/20b (analysis and quick calls) on Bedrock's `bedrock-mantle` endpoint — not Claude, not Nova
  (both have a zero token quota on this account). Don't let a viewer assume Claude just because Bedrock is on
  screen.
- Typing "stop" does **not** end the session anymore (owner decision, removed outright, not patched — see
  `DECISIONS.md` and `docs/PROJECT_HISTORY.md` §3, Nov 25 entry). Don't type "stop" on camera expecting it to end
  the chat — it won't, and showing that live would demonstrate the opposite of what's true. If you want to show a
  safety line firing, either narrate a past example from the reveal's "safety lines" section, or show Exit itself
  ending the chat instantly and cleanly (segment 4 already covers this).
- Do not type a real distress phrase on camera to "test" the distress detector. Narrate it instead, or point at a
  past logged intervention in the reveal.
- The "mostly built on a phone" angle is a real, verifiable, and distinctive detail — most hackathon demos assume a
  laptop and a local dev loop the whole way. Worth a specific, honest sentence, not a throwaway line.
- Screenshots to reuse if needed for b-roll: `docs/screenshots/` (the `e2e/` folder is git-ignored and local-only,
  don't reach for it).
- The current intro video (Seedance 2.5, ~15s, compressed to ~2.6MB) is already shipped at
  `frontend/public/intro.mp4` — segment 1 can use it directly.
- Kiroween's submission deadline is **Dec 4, 2026, 2:00 PM PT** — plan the testing-then-record-then-write sequence
  with that as the hard stop, not a soft target.
