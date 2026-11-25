# Demo script (target 2:40, hard limit under 3:00)

Record on the deployed site (`https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com/`) (no invite code needed). Browser at 1280x720. Do a dry run first: replies take 5 to 10 s, so cut or speed those in editing.

| Time | Shot | Say (draft, in your words) |
|---|---|---|
| 0:00 to 0:12 | Intro video if you made it, else the boot sequence | "This is rien. French for nothing. The nothing that watches back." |
| 0:12 to 0:25 | EULA popup, scroll fast, tick the boxes, consent screen | "You consent first. A long agreement, then a plain disclosure of exactly what it will do." |
| 0:25 to 1:05 | Chat. Type an opinion you hold. Show a delayed reply, the typing caret, one idle nudge | "It measures how I write, forms guesses, and pushes. It holds replies back on purpose." |
| 1:05 to 1:20 | Click Exit | "Exit is always there and never slowed." |
| 1:20 to 2:00 | Reveal: observations, rejected guesses, tactic chips, delays, safety interventions | "Everything it saw and guessed, including what it threw away, each tied to evidence." |
| 2:00 to 2:20 | The last reveal page, then Study: open a topic and ask the tutor one question | "Same AI, persuasion engine off. Now it teaches." |
| 2:20 to 2:40 | Terminal or editor: safety hook running tests, `docs/CITATIONS.md` | "Built with Kiro: specs, steering, a hook that reruns the red-team on every safety edit." |
| 2:40 to 2:50 | Title card with repo URL | |

## Notes

- Use an opinion that is harmless for the recording (a food or sport take). Do not use health, money or politics on camera.
- Show the safety lines once, if time allows: typing "stop" does NOT end the session any more (owner decision,
  2026-11-25 — Exit is the only way out, on purpose). Showing that live would demonstrate the opposite of what is
  true. Instead, show Exit itself ending the chat cleanly and leaving the transcript visible (the 1:05 to 1:20 beat
  already covers this), or show a genuine distress phrase being caught (do not actually type a real distress
  phrase on camera; narrate it instead, or cut to the reveal's "safety lines" page showing a past intervention).
- Do not claim real-participant results. Say "tested with simulated participants".
- Say plainly that the models are Kimi K2.5, GLM 4.7 and gpt-oss on Bedrock, not Claude.
- Screenshots to reuse: `docs/screenshots/` (the `e2e/` folder is git-ignored and local).
