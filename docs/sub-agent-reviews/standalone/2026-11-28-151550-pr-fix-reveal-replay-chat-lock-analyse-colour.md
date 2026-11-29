# Replay controls move to a sticky bar, ended chats lose the Reveal button

Replay play/step/skip controls move out of the fixed-corner popup into a sticky bar at the top of the Rewind page. The replay now stops itself when its stage leaves the DOM, and scrolls instantly (not smoothly) to follow a line that wraps while typing. An ended chat's banner now shows only the message, with no "Show me what happened" button. Exit hands its returned debrief to the Reveal cache, so the Reveal tab opens without a second request. The chat log gets the same raised surface as Analyse. Typecheck (`tsc --noEmit`) passes.

Watch for: no frontend tests cover the new replay cancellation or the Exit-to-Reveal cache handoff (confirmed); `rewind.ts` has leftover trailing-whitespace lines from the `showState()` removal (confirmed).

**Verdict**: APPROVED

## High-level view

The replay controls were a popup behind a corner button. They are now a bar pinned to the top of the Rewind page, which removes a tap and a hidden panel. The corner component stays in use by Study, so only its Replay usage and one comment are removed.

The replay previously kept typing, ticking and scrolling after the reader navigated away. It now checks whether its stage is still attached before each step and stops if not. A fresh player is built on return, paused at the start.

Exit no longer needs the banner button. It writes the debrief it received into the Reveal cache, so the menu's Reveal entry renders immediately. A chat ended by the server has no cached debrief and fetches as before.

<details>
<summary>Issues (2)</summary>

1. **Leftover whitespace in rewind.ts** (confirmed) — blank lines and trailing spaces remain where `showState()` calls were deleted (`done()`, the play and step handlers). Strip them.
2. **No tests for the new behavior** (confirmed) — add a test that detaching the stage stops the replay, and one that Exit followed by opening Reveal makes no second `api.reveal` call.

</details>

<details>
<summary>Details</summary>

## Exit hands its debrief to the Reveal cache

`cacheReveal(id, r)` overwrites the module-level `cached` in `reveal.ts`, which `chatExamples` for Study also reads, so Study lessons see an exited chat's examples without Reveal being opened first. `gone()` in `rewind.ts` mutates state (cancel token, `playing`) inside a predicate; that is intended but easy to misread.

## Not tested

The repo has no frontend test directory. Not tested: cancellation on detach, the instant-versus-smooth scroll choice, the submit guard when locked, and the banner showing only the message. The backend tests do not cover any of these.

</details>

<details>
<summary>File map</summary>

- `frontend/src/rewind.ts`: sticky controls, `gone()` cancellation, wrap-triggered instant scroll
- `frontend/src/chat.ts`: banner button removed, `cacheReveal` on Exit, submit guard when locked
- `frontend/src/reveal.ts`: new exported `cacheReveal`
- `frontend/src/corner.ts`: comment no longer mentions Replay
- `frontend/src/styles.css`: `.rewind-bar`, `.banner.locked`, `.log` surface

Full diff: `git diff main` on branch `fix/reveal-replay-chat-lock-analyse-colour`.

</details>
