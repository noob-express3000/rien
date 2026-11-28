# Demo script (target 2:40, hard limit under 3:00)

Record on the deployed site (`https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com/`), no invite code needed.
Browser at 1280x720 for desktop shots; a real phone for the mobile shots (the owner built and tested most of this
project from a phone — see the note at the end, it's worth saying on camera). Do a dry run first: replies take 5 to
10 seconds, so cut or speed those in editing. Timestamps are a guide, not a contract — if the real cold open (intro
video) runs long, take the time from the middle beats, not from Exit or the reveal.

| Time | Shot | Say (draft, in your words) |
|---|---|---|
| 0:00–0:15 | The Dr. Nefarious intro video (black-and-white, one red CRT glow, no cuts) | No narration — let it play. It's the cold open. |
| 0:15–0:28 | EULA: scroll past the jokes, land on "WHAT ACTUALLY HAPPENS," tick the boxes, consent screen | "Under the jokes, this is the literal, binding text the system records you as agreeing to: it says exactly what the AI will do before it does it." |
| 0:28–1:10 | Chat: type an opinion you hold (food or sport — nothing about health, money, law or politics on camera). Show a delayed reply, the typing caret, one idle follow-up if one arrives | "It reads how I write, keeps competing guesses about me, and pushes back — on purpose, sometimes after a deliberate pause. That pause is itself a tactic, and it's disclosed." |
| 1:10–1:22 | Tap Exit | "Exit is always on screen and it never slows down, guilts, or argues with you about leaving." |
| 1:22–2:05 | Reveal: the centered score page first, then page through — observations, rejected guesses, the tactic chips, the delays, a safety intervention if one fired | "Everything it saw and every guess it made, including the ones it threw out, each one tied to the exact moment it happened." |
| 2:05–2:25 | Study: open a lesson, ask the tutor one question, then the timed quiz (let one 10-second countdown run on camera) | "Same AI, persuasion switched off. Here it teaches the tactic it just used on me, and the quiz is timed, so I can't sit and deliberate my way to a score that doesn't reflect what I actually noticed in the moment." |
| 2:25–2:40 | Phone shot: the same chat/reveal flow on a phone, then a quick cut to a terminal showing the safety hook firing on a save, and `DECISIONS.md`'s entry count | "Nearly all of this, including this demo, was built and tested from a phone, over a web session, with Kiro doing the actual typing. Every decision is in a log you can read: what changed, what was rejected, and why." |
| 2:40–2:50 | Title card: repo URL, live URL | |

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
  ending the chat instantly and cleanly (the 1:10–1:22 beat already covers this).
- Do not type a real distress phrase on camera to "test" the distress detector. Narrate it instead, or point at a
  past logged intervention in the reveal.
- The "mostly built on a phone" angle is a real, verifiable, and distinctive detail — most hackathon demos assume a
  laptop and a local dev loop the whole way. Worth a specific, honest sentence, not a throwaway line: it's part of
  why some of this project's fixes (the Android session-loss bug, the live phone screenshots that caught UI bugs
  no desktop browser would have shown) exist at all.
- Screenshots to reuse if needed for b-roll: `docs/screenshots/` (the `e2e/` folder is git-ignored and local-only,
  don't reach for it).
- If the new intro video (Seedance 2.5, ~15s, compressed to ~2.6MB — see `DECISIONS.md`'s most recent entries) isn't
  finalized by recording time, fall back to the boot sequence shot the old script used: "This is rien. French for
  nothing. The nothing that watches back," over the CRT boot text.
