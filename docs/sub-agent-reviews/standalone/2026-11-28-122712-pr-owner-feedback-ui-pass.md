# Owner-feedback UI pass: persistent session, full-screen Analyse, centred Reveal, timed Quiz, For You lesson

Four commits on `owner-feedback-ui-pass` (f471f74..5db1fa5) move session tokens to localStorage, rebuild Analyse as a full-screen chat with an Edit button, restructure Reveal (no "The End" page, centred pages, fixed pager), and rebuild Study as Lessons / Quiz / For You with a 10-second auto-advancing quiz. A new endpoint `POST /v1/sessions/{id}/lesson` backs For You. The For You boundary holds, and the other briefing items are mostly sound. One consent-matching regression is confirmed: the Reveal's background-sound disclosure line was deleted while the sound behaviour stays. Briefing item 2 is a judgment call that doesn't reach the Reveal as a flaw.

Watch for: (1) **confirmed** the "The background sound got lower and closer as the chat went on." line was removed from Reveal and has no replacement, which reopens the SOUND_BRIEF B3 / safety rule 12 bug; (2) **confirmed** a quiz timeout gives no "time's up" message, only a green highlight and the wrong-answer sound; (3) **likely** the consent text doesn't mention the timed quiz or model-written lessons, though neither changes persuasion of the participant; (4) **confirmed** tokens in localStorage have no client-side expiry or sign-out control.

**Verdict**: NEEDS_CHANGES

## High-level view

Session tokens now live in localStorage (with a one-time migration from sessionStorage) so Android tab eviction no longer drops the chat. The invite code was already kept in localStorage before this branch, so the new exposure is the live session token on a shared device. Server-side data is erased after 72 hours per the EULA, which limits what a stale token can reach, but nothing on the client removes it earlier.

For You is a clean addition. The endpoint takes no client input, reads only quiz events and the knowledge library, and calls the tutor provider with library notes and no history. No chat turns are touched, so the "tutor teaches, never feeds the persuasion engine" boundary holds. It shares the tutor's per-session cap (40) and the daily invite quota with Ask RIEN and "Another", and surfaces server errors through `errorText`.

The quiz no longer asks fair-vs-manipulation. That removal is described in the code as a pacing choice by the sub-agent; the briefing says the owner asked only for simplification and timing, so it is an unrequested scoring change. The Reveal copy degrades correctly: the fair-vs-manipulation clause appears only when some card has a non-null `fair_guess`, so new sessions read "you named the tactic right X of N times" and old sessions are unchanged. A timed-out card is recorded with `guess: null` and counts as a miss.

Reveal lost its last page. "Go to Study" is gone, the download button now rides at the foot of the final section, and the background-sound disclosure line went with the old page. The sound itself is untouched, so behaviour and disclosure no longer match.

Analyse results are now a full-screen chat with Summary and Edit buttons. Edit returns to the form with the typed text intact because `draft` is held in memory, and the result is discarded rather than kept.

<details>
<summary>Issues (7)</summary>

1. **Background-sound disclosure removed (confirmed, blocking)** — restore the `sound.deepHeard()` line on the last Reveal page (or another page that always shows). Add a test so it can't silently disappear again.
2. **Silent quiz timeout (confirmed)** — add a visible "Time's up" line (or label) when `picked` is false, in both the card quiz and the live round. A screen-reader user currently gets no announcement either; add an `aria-live` region.
3. **Fair-vs-manipulation step removed without owner request (confirmed)** — confirm with the owner that dropping this dimension was intended. The backend and Reveal still support `fair_guess`, so it is cheap to restore.
4. **localStorage tokens have no expiry or sign-out (confirmed)** — at minimum store a timestamp and ignore tokens older than 72 hours (matches the EULA retention), and mention the change in the EULA. Optionally add a "forget this device" control.
5. **Consent text silent on timed quiz and model-written lessons (likely)** — add one sentence to the Study part of the agreement, or record an owner decision that existing wording covers it. Bump the EULA version only if the owner agrees.
6. **Go to Study removed from Reveal (possible)** — out of scope per the briefing. Check that Study is reachable and unlocked from the menu after a reveal; if so, no action beyond owner sign-off.
7. **Shared tutor quota (likely, minor)** — For You, "Another" and Ask RIEN draw from the same 40-per-session cap and the daily invite quota. The message ("that is enough for one session") is shown, but it doesn't say why For You stopped working. Consider a more specific message, or leave it and record the decision.

</details>

<details>
<summary>Details</summary>

## Reveal no longer discloses the background sound

On main, the last Reveal page showed `sound.deepHeard()` ? "The background sound got lower and closer as the chat went on." (reveal.ts, removed in 9c5f2a8). After this branch `deepHeard` has no consumers outside sound.ts (confirmed by grep). docs/SOUND_BRIEF.md line 42 states the reveal must say so, because an undisclosed mood-shifting sound is itself a persuasion technique, and safety rule 12 requires consent and behaviour to match. The deep bed still plays. This was not an owner-requested removal and it is a regression of a previously fixed issue. The fix is a one-line re-add to the final page body in `pages()`.

## Quiz timer, reduced motion and timeouts

The bar runs as a 10-second CSS `scaleX` animation, only under `prefers-reduced-motion: no-preference`. With either the OS preference or the site's own `reduce-motion` class set, `timerBar` adds `.steps` and updates width once per second via `barFraction`. That is 1 Hz, within the "no more than 3 flashes a second" rule, and the `:not(.steps)` selector keeps the two modes from overlapping when the site toggle disagrees with the OS setting. `freezeBar` stops the bar on pick or timeout.

On timeout the answers lock, the correct one gets a `.right` ring, `sound.wrong()` plays, and the quiz advances after 900 ms. Nothing says the time ran out, and 900 ms is short for someone reading the correct answer. Colour is the only signal for right/wrong in the card quiz (ring colours `--me` / `--rien`), so a colour-blind or screen-reader user doesn't learn the outcome. The old "Right / It was X" text was removed. Add text feedback and an `aria-live` announcement. A tight 10 seconds with no accommodation is also an accessibility concern for slower readers; consider honouring the reduce-motion setting to extend or pause the timer, but that is an owner call.

The live round stops after a timeout until the person presses Continue, which avoids spending model calls on an idle tab.

## For You lesson endpoint and the chat boundary

`QuizMixin.lesson` reads `list_events` for the session and uses only QUIZ_CARDS / QUIZ_ANSWER / TUTOR payloads to choose a topic, then calls `provider.tutor(ask, [], notes)` with a fixed prompt and library notes. It never calls `list_turns` or reads hypotheses. The boundary holds.

## Session tokens in localStorage

`storage.stored()` reads localStorage, migrates any sessionStorage value, and clears both on erase. The comment in api.ts says erasing the chat clears the tokens. There is no age check, so a token for a session the server has since erased stays in the browser until the next failed call. The EULA wording was not changed and doesn't promise tab-close clearing (confirmed by grep of docs/EULA.md), so the disclosure claim holds. The remaining risk is real but modest: the invite code was already persisted in localStorage before this change, so someone with access to the browser already had entry. Still, an active chat session token belongs in a different category from an entry code, because it grants reading the stored chat log until the 72-hour deletion. Adding a stored timestamp and expiring at 72 hours is a small change.

## Fair-vs-manipulation dropped from the quiz

`results.push({ ..., fair_guess: null })` is now unconditional. Backend `fair_correct` is computed as `None == card["fair"]`, so it is always false for new sessions; it is not displayed after the Reveal change but may still be counted in analytics or a reveal metric elsewhere. Worth a grep before merge (not traced; possible). The Reveal quiz copy itself reads fine without the clause.

## Analyse full-screen view and Edit

Edit clears `lastResult` and rebuilds the form from `draft`, so the text survives and the results are dropped; running the analysis again costs a model call. That is a deliberate trade, but users who press Edit by accident lose their results. A short confirm or keeping the result until the text changes would avoid that. The page also now removes the "not placed" explanation and the multi-part summary note, which is fine as assistive text, but the "could not be read" note was retained, which is right.

## Removed explanatory text

Removing the Study subheadings, tutor starters and the "Ask RIEN" description line is fine. Dropping "Rien with its persuasion switched off. It teaches; it does not work on you." from the tutor box does remove a statement about what the tutor is. That sentence also served disclosure (it tells the participant the tutor isn't persuading them), so the owner should confirm that loss is intended. The For You lesson has no equivalent label either, so the participant isn't told that the text is model-generated, which is the content of issue 5.

## Tests

New backend tests cover the lesson endpoint, topic preference and auth. Frontend tests cover storage and the question clock. Not tested: the Reveal sound line, the timeout message, reduced-motion stepping in a browser, Analyse Edit round-trip, the Android eviction scenario that motivated the localStorage move. Nothing was checked in a browser.

</details>

<details>
<summary>File map</summary>

- backend/app/engine_quiz.py: new `lesson()`
- backend/app/routes.py: `/lesson` route
- backend/app/reveal_sections.py: quiz claim hides the fair clause when no fair guesses
- backend/tests/test_tutor.py: For You tests
- frontend/src/storage.ts (+test), api.ts: localStorage session storage
- frontend/src/quiztimer.ts (+test), study.ts: timed quiz, tabs, For You
- frontend/src/reveal.ts, frame.ts: Reveal restructure, empty-state copy
- frontend/src/analyse.ts, chatparse.ts (+test): full-screen conversation, tags, Edit
- frontend/src/tutor.ts: bare tutor box
- frontend/src/styles.css, boot.ts, main.ts: styling and small wiring
- scripts/e2e_ui.py, scripts/live_ui_check.py, docs/*: script and doc updates

Full diff: `git diff main...owner-feedback-ui-pass`

</details>
