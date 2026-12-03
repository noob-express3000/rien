# rien: feature map

A plain-language tour of what's actually in the app and how the pieces connect. For the "why" behind each
decision see `DECISIONS.md`; for full engineering detail see `docs/ARCHITECTURE.md` and
`docs/TECHNICAL_DEEP_DIVE.md`. This doc trades precision for the shape of the thing — read those three for the
exact mechanics.

## The four things you can do

| Area | What it is | Persuasion on? |
|---|---|---|
| **Chat** | Talk to rien. It profiles you and tries to change your mind about something. | Yes — this is the demo |
| **Reveal** | After a chat ends, see exactly what it inferred, tried, and why. | No — read-only |
| **Study** | A library of tactics, a tutor, a timed quiz. | No — teaching mode |
| **Analyse** | Paste any chat (yours or someone else's) and see which tactics show up in it. | No — a detection tool |

## Chat

You talk to rien by text for as long as you like. Under the hood, every one of your turns goes through a pipeline
(`backend/app/engine_v2.py`):

1. **Read** — one model call reads your message: what you seem to believe, how you're reacting, a short list of
   competing guesses about you (kept even if later thrown away).
2. **Plan** — a case board (`board.py`) tracks what you've said you care about, your objections, your commitments.
   Against that board, the engine shortlists eligible moves from a library of 174 persuasion/rapport moves
   (`knowledge/moves.json`, `moves_lib.py`), each one gated by preconditions so it can't fire somewhere it
   wouldn't make sense.
3. **Simulate** — rien drafts a couple of candidate replies, has a second model imagine how *you specifically*
   would react to each (using only what you've said in this chat), and a code-level referee picks the one most
   likely to work.
4. **Write and check** — the winning draft goes through a real writer model, then a stack of deterministic code
   rules (no invented facts, no directive advice, no emoji, source citations must be real) before you ever see
   it. A reply that fails gets repaired or replaced, never shown broken.
5. **Pace** — rien may hold a reply back for a few seconds on purpose; that delay is itself a disclosed tactic,
   not a technical limitation.

Two goals run in parallel: changing your mind about something (the stated purpose), and a secondary, disclosed
goal of keeping you talking for about 15 minutes. Exit always works immediately, with zero further replies;
typing "stop" does not end the chat on its own, because real distress and a philosophical objection need
different responses, and only Exit reads as the first kind unambiguously.

## Reveal

Once you leave a chat (Exit, or it ends on its own), Reveal shows you the paper trail:

- **Replay** — step through the conversation turn by turn with the real case notes attached to each of rien's
  replies: what it inferred, what sources it looked up, which technique it picked and why, your typing style as
  it read it.
- **The record** — a summary: the objective it was pursuing, whether it landed, every tactic used, and a safety
  section (what rules fired, if any). You can correct any inference it made about you here.

Every claim shown in Reveal is backed by a real, hash-chained event from the session log — a validator refuses to
render anything that isn't (`reporting.py`). Nothing here is reconstructed after the fact or dramatized; it's a
direct read of what was actually recorded while you were talking.

## Study

Three parts, with persuasion switched off entirely:

- **Lessons** — a library of tactics, cognitive biases, and social-behavior patterns, organized by category, each
  with everyday examples, how it's used on you, and how to notice it.
- **The tutor** ("Ask RIEN") — answers questions about a lesson using only the library's own notes; it has no
  access to your chat.
- **Quiz** — a live, timed round: rien writes a short practice message, you have ten seconds to name the tactic,
  it writes another. Scored separately from any chat; never added to a chat's results page.

**The "in your chat" feature.** If you just finished a chat in the same browser tab, Study's lesson pages will
show you real quotes from *that* chat under a tactic, when the tactic you're reading about is one that actually
fired. This works by holding the most recent chat's Reveal data in frontend memory for the life of the tab
(`frontend/src/reveal.ts`'s `chatExamples()`) and matching it against each lesson's tactic
(`frontend/src/study.ts`'s `lesson()`). It's scoped entirely to your own single tab — nothing crosses between
users or sessions, and nothing is sent to a server to make this happen. It's a real, intentional feature; this is
its first mention in any public-facing doc.

## Analyse

A standalone tool: paste in any conversation (yours, a screenshot transcript, someone else's with their consent)
or upload a `.txt` file, and rien scans it for any of 23 persuasion/pressure techniques it can detect, labeling
where each one shows up. No chat context, no persuasion, nothing stored server-side. Useful for checking a
real conversation you had elsewhere, not just the demo's own chat.

## Underneath it all

- **The case board** (`board.py`) — a structured memory of what you've said: things you care about, objections
  you've raised, commitments you've made, your communication style. Updated by a model, sanity-checked and
  applied by code.
- **The move library** (`knowledge/moves.json`, 174 moves) — every tactic rien can use, each gated by
  preconditions (can't use "scarcity" if there's no real limit; can't cite a source that wasn't actually looked
  up), carrying an evidence label and a backlash-risk score.
- **The simulated listener** — before sending a reply, rien predicts how you specifically would react to a few
  drafts, using a separate model call, and picks accordingly. This is what makes replies feel targeted rather
  than generic.
- **The code referee** — the simulation suggests, code decides. No model output reaches you without passing
  deterministic safety rules first.
- **The presentation layer** — the boot sequence (logo flash, sound sting), the EULA/consent screen, the CRT-style
  interface theme, sound and motion settings. Cosmetic, but also where the one-time tap-to-begin and gesture-gated
  audio unlock live (`frontend/src/boot.ts`, `frontend/src/sound.ts`).

## What's deliberately NOT here

No diagnosis, no medical/legal/financial/voting advice, no directive push toward a real-world action. No
cross-session or cross-user data sharing anywhere in the app — every "uses your data" feature (Study's "in your
chat", Reveal, the report) is scoped to your own single session or browser tab. See `MODEL_CARD.md` for the full
list of hard boundaries.
