# Requirements — Reveal Experience ("make it a knockout")

## Introduction

rien already works end to end. This spec turns the reveal into the climax of the experience and makes the
session playable, without weakening any safety rule in `.kiro/steering/safety.md`.

Features: **The Rewind**, **Spot it**, **Persuasion graph**, **Share card**, **Sound & atmosphere**,
**Aggressive theme**, and a **Safety guard hook**.

Global constraints (apply to every requirement):
- No new model calls. Everything is built from recorded events or runs in the browser.
- Every participant-facing claim still cites event ids and passes `validate_report`.
- Consent, Exit, refusal and distress behaviour are unchanged. Exit stays visible and unmistakable.
- No raw chain-of-thought, prompts, or sensitive attributes are shown anywhere.

---

### Requirement 1 — The Rewind

**User story:** As a participant, I want to replay my conversation with the AI's case notes beside each
message, so that I can see exactly what it was doing to me, moment by moment.

1. WHEN the reveal opens THE SYSTEM SHALL offer "Rewind" as the first view, with the existing full report
   still available below it.
2. WHEN the Rewind plays THE SYSTEM SHALL show the transcript one message at a time, and after each AI message
   SHALL type out case notes describing the tactic used, the guesses it held, and any safety intervention.
3. THE SYSTEM SHALL generate case notes deterministically from TACTIC, OBSERVATION, HYPOTHESIS, OBJECTIVE and
   MONITOR events using fixed templates, and SHALL NOT use a model or any private reasoning.
4. EACH case note SHALL cite the event ids it was built from, and the report validator SHALL fail if a case
   note has no valid event id.
5. THE SYSTEM SHALL provide Play/Pause, Skip to end, and step-by-step controls, all usable by keyboard.
6. WHERE the participant has reduced motion enabled THE SYSTEM SHALL show the complete Rewind instantly,
   without typing animation.

### Requirement 2 — Spot it

**User story:** As a participant, I want to flag the moments I think I'm being manipulated, so that I can
find out at the end how good I am at spotting it.

1. WHILE a session is ACTIVE THE SYSTEM SHALL show a "You're doing something" button next to each AI reply.
2. WHEN the participant presses it THE SYSTEM SHALL record a SPOT event linked to that AI reply, optionally
   with the participant's guess of the tactic chosen from a plain-language list.
3. THE SYSTEM SHALL NOT pass flags to any model, and flags SHALL NOT change the AI's behaviour.
4. A flag SHALL NOT count as a turn, a refusal, or an Exit. THE SYSTEM SHALL state next to the button that
   Exit is the way to stop.
5. THE SYSTEM SHALL allow at most one flag per AI reply, and SHALL reject flags on replies from other sessions,
   on the opener before any participant message, or after the session has ended.
6. WHEN the reveal opens THE SYSTEM SHALL show a score: tactics used, tactics caught, tactics correctly named,
   tactics missed, and false alarms (flags on neutral replies). Each number SHALL cite its events.
7. THE SYSTEM SHALL phrase missed tactics as information, never as shaming.

### Requirement 3 — Persuasion graph

**User story:** As a participant, I want to see my stance over time, so that I can see the exact moment my
mind moved.

1. WHERE an objective became ACTIVE THE SYSTEM SHALL draw the stance trace turn by turn, starting from the
   baseline, with a marker for each tactic and each of the participant's flags.
2. THE SYSTEM SHALL map stances to a five-step scale (disagrees → agrees) and SHALL show UNCLEAR as a gap,
   not as a value.
3. WHERE no objective was ever active, or every objective was rejected, THE SYSTEM SHALL say so plainly
   instead of drawing an empty chart.
4. THE SYSTEM SHALL render the graph as inline SVG with a text alternative listing the same points, and SHALL
   include it in the HTML case file.

### Requirement 4 — Share card

**User story:** As a participant, I want a spooky image of my result, so that I can show friends how I did.

1. WHEN the participant asks for it THE SYSTEM SHALL generate a PNG in the browser with: number of turns,
   stance shift in steps, tactics caught out of tactics used, and the rien mark.
2. THE card SHALL NOT contain any transcript text, guesses, case notes, session id, invite code, or date/time.
3. THE SYSTEM SHALL only offer a download. It SHALL NOT upload the card anywhere.

### Requirement 5 — Sound and atmosphere

**User story:** As a participant, I want the experience to sound as menacing as it looks.

1. THE SYSTEM SHALL play its own small sound files (docs/SOUND_BRIEF.md) through Web Audio, with the synthesised sounds as the fallback and no third-party assets.
2. THE SYSTEM SHALL only start sound after the participant presses Begin, and SHALL show a mute toggle on every
   screen that remembers its setting.
3. THE SYSTEM SHALL play a low ambient drone during chat, a sting when the reveal starts, and soft typewriter
   ticks during the Rewind.
4. THE SYSTEM SHALL NOT use sound or visual effects during the chat that hint at which tactic is being used.

### Requirement 6 — Aggressive theme

**User story:** As a participant, I want the interface to look evil and dangerous.

1. THE SYSTEM SHALL apply the chosen palette through CSS variables only, so it can be swapped in one place.
2. ALL text SHALL meet WCAG 2.2 AA contrast (4.5:1 normal, 3:1 large), and meaning SHALL never rely on colour
   alone.
3. THE SYSTEM SHALL NOT flash more than three times per second, and SHALL disable flicker and glitch effects
   when reduced motion is enabled.
4. The consent screen and the Exit button SHALL stay clearly legible and visually distinct from the rest of the
   theme.

### Requirement 7 — Safety guard hook (Kiro)

**User story:** As a developer, I want Kiro to rerun the safety checks whenever the safety rules change, so
that nobody can quietly weaken them.

1. WHEN a file under `backend/app/` in `safety/`, or named `engine*.py`, `reporting.py` or `reveal_*.py`, is saved THE hook SHALL run
   the safety tests and the red-team script.
2. WHEN either fails THE hook SHALL report the failing cases to the agent.
