# Recorded sound files wired into sound.ts, synth kept as fallback

The branch replaces the all-synthesised Web Audio in `sound.ts` with 17 recorded files (13 effects, 4 beds, each as .ogg and .mp3). A new `soundfiles.ts` loader fetches and decodes them after the first tap, and the old synth plays whenever a file is missing or still loading. It adds new call sites for page, menu, ask, error, exit, unlock, right and wrong sounds, a chat bed that crossfades to a "deep" bed from turn 8, a disclosure line on the reveal's last page, a `build_sound.py` encoding pipeline, and a backend MIME and test change. Backend tests, `tsc` and the 12 frontend tests pass when run here. No audio was auditioned.
Watch for: the new reveal sentence "The background sound got lower and closer as the chat went on." renders for every participant, including those whose chat ended before turn 8 or whose deep bed never played (confirmed). That breaks the project's own disclosure rule, and a false disclosure is worse than none.
**Verdict**: NEEDS_CHANGES

## High-level view

Loading is well isolated. The loader never throws, remembers failures, rejects HTML served in place of a missing file, and one-shots never wait on a download, so the worst case is the old synth sound. The backend change only adds two MIME types and a test, and the test covers headers, no gzip and `no-cache`.

The deep bed is where the branch conflicts with its own principle. Playback depends on turn count, on the file having loaded, on the audio context running and on the user not having muted. The disclosure line depends on none of these. It needs a condition, or wording that stays true when the bed did not play.

The other judgment calls hold up. The boot tick arithmetic works, but the same rate rule is still broken in the Rewind and the tick effect is exempted from the throttle. The Exit sound plays after the server round trip, and what it sounds like (a CRT switching off) does not match the "door closes" metaphor in the brief and a stale CSS comment. Study and Analyse are silent by design and documented. The rate-limit sound is covered through the chat-send path, and gaps remain elsewhere.

<details>
<summary>Issues (7)</summary>

1. **Unconditional deep-bed disclosure (confirmed)** — `reveal.ts` adds the line on the last page for everyone. Gate it on `r.session.turn_count >= DEEPEN_AT` (export the constant). Better, record in session or local state that the deep bed actually started, and show the line only then.
2. **Deepen is silently skipped on resume (confirmed)** — `chatView` calls `startDrone()` then `deepen()` when `count >= 8`, but `bedNow` is still null because the chat bed loads asynchronously, so `deepen()` does nothing until the next reply. A participant who reloads and only reads never gets the deep bed. This compounds issue 1.
3. **Rewind ticks exceed the stated rate rule (confirmed)** — `rewind.ts` ticks every 4th character at 24 chars/s, which is 6 per second, and `GAP["fx-tick"] = 0` removes any throttle. The brief says no effect that accompanies a visual repeats more than 3 times a second, and "every third character at most" for E1. Boot was fixed and Rewind was not. Tick every 8th character, or give `fx-tick` a 0.33 s gap.
4. **Exit sound after the round trip (confirmed)** — `sound.exit()` runs after `await api.exit()`, so it lags the tap by network latency while the CSS comment says Exit "answers the tap at once". A slow response also gives a click, then silence, then the sound. Consider playing it at the tap and calling `sound.error()` on failure.
5. **Exit sound and metaphor mismatch (confirmed)** — the brief's E4 describes "The door closes." veil and `styles.css:177` has a comment about a door, but no veil exists in code. The sound is a CRT switching off, and `chat.ts` notes the owner wanted Exit not to feel like a door slamming. Owner call: confirm the sound fits, or fix the brief and CSS comment wording.
6. **Click throttle looser than the rule (likely)** — `fx-click` gap is 0.1 s (up to 10 per second). It is feedback for taps, not tied to a flashing visual, so this may be intended, but the code comment says nothing repeats more than 3 times a second. Fix the comment or the gap.
7. **Reveal bed can outlive the reveal (possible)** — `stopDrone()` only ends chat and deep beds, so a `reveal` bed continues past the "erase" path in `frame.ts` (line 343) into consent until the EULA's `bed("boot")`, and past an already-accepted EULA with no bed call at all. Check by erasing from the reveal with the EULA already accepted.

</details>

<details>
<summary>Details</summary>

## Deep bed and the reveal disclosure line

`chat.ts` calls `sound.deepen()` after each reply once `turn_count >= 8`. `deepen()` only fires when the chat bed is the current bed and the deep file is already decoded, otherwise it silently does nothing and retries on the next reply. So even a participant who reaches turn 8 may never hear the deep bed (slow load, decode failure, muted, audio never unlocked). Meanwhile the reveal's last page appends `el("p", { class: "k" }, "The background sound got lower and closer as the chat went on.")` to every reveal with no condition. The sentence is false for any participant with fewer than 8 turns and for anyone whose deep bed did not start. The project's SOUND_BRIEF.md says this site discloses every technique it uses, so a disclosure that can be untrue undermines that. The minimal fix is a turn-count gate. The honest fix is to remember that the deep bed actually started, since turn count alone does not cover load failures or mutes.

On resume the order is `startDrone()` then `deepen()`. `startDrone` goes through `bed("chat")`, which loads asynchronously and sets `bedNow` later, so `deepen()` sees no current bed and returns. The deep bed starts only after the next reply, and not at all if the participant just reads.

## Tick rates: boot arithmetic holds, Rewind does not

Boot has 7 lines at 260 ms each, with a 650 ms pause after the "FAILED" line (index 4). The old code ticked on every line, so ticks came at roughly 3.8 per second and exceeded the 3-per-second limit. Ticking even-numbered lines (0, 2, 4, 6) gives gaps of 520 ms, 910 ms and 910 ms, about 1 to 2 per second, so the justification is correct. The same rule is still broken in `rewind.ts`, where a tick every 4th character at 24 chars/s is 6 per second. This predates the branch, but this branch added `GAP["fx-tick"] = 0`, so the throttle that would have caught it is off by design.

## Exit sound

`sound.exit()` is called in `doExit` after `await api.exit(s)` succeeds and before `lock(...)`, which immediately calls `stopDrone()` and fades the bed. The failure path calls `sound.error()`. The mismatch is semantic. The brief names E4 "the 'The door closes.' veil", the CSS comment says "the door closes over the chat", and no such veil exists in code. The recorded sound is a CRT turning off, which is a different image from a door. This is a copy and brief consistency problem for the owner, not a functional bug. The click that the global handler plays on the Exit button also precedes it, so the participant hears click, a network-length gap, then the exit sound.

## Error sound coverage and rate limits

`sound.error()` is called in the chat-send and Exit catch blocks. A rate-limit response (429) arrives through those same catches as an ApiError, so rate limiting in chat is covered, and the brief's E10 is a single sound for "network, rate limit". The real gap is other surfaces. Study quiz, Analyse and reveal fetch errors show text and make no sound. The brief does not require them, so this is optional.

## Beds, Study and Analyse silence, and stale-bed risk

`bed-study` was never generated. `study.ts` and `analyse.ts` call `bed(null)`, so those places are quiet, which the code comment and SOUND_BRIEF.md "Status" both say. This is honest and low risk. `stopDrone()` deliberately leaves non-chat beds alone, so the reveal bed is only ended by a later `bed(...)` call. The erase path in `frame.ts` calls `stopDrone()` and goes to consent, which would leave the reveal bed playing until some other call replaces it (issue 7, not traced in a browser).

## Loader, MIME types and tests

The loader tests cover URL choice, the audio sniff, load-once and fail-once. They do not cover `sound.ts` itself, so the beds, `deepen()` ordering, the GAP throttle and the fallback to the synth are untested, and nothing loads real audio in a test. The backend test serves tiny fake ogg and mp3 files and checks content type, no gzip, `no-cache` and the CSP and security headers, which is the right coverage for the main.py change.

## Build pipeline

`build_sound.py` is deterministic from the raw takes in `frontend/sound-src/` (18 raw mp3s are committed, and the brief says they are "not served or built"). No test runs the script. Loop seam quality and loudness were measured programmatically only, never heard.

## Stale doc and docs edits

The `.kiro/specs/reveal-experience/requirements.md` fix is accurate. SOUND_BRIEF.md "Status" matches the code, except that its rule "typing ticks every third character at most" now applies to Rewind only by intent, not in code (issue 3).

</details>

<details>
<summary>File map</summary>

Full diff: `git diff origin/main...origin/wire-sound-files`.

- `frontend/src/sound.ts`: file playback, beds, throttle, synth fallback, new effect methods
- `frontend/src/soundfiles.ts`: new fetch/decode loader and audio sniffing
- `frontend/src/sound.test.ts`: loader unit tests
- `frontend/src/chat.ts`: deepen at turn 8, exit and error sounds
- `frontend/src/reveal.ts`: reveal bed, page and unlock sounds, disclosure line
- `frontend/src/boot.ts`: tick every other line
- `frontend/src/frame.ts`: ask and menu sounds, silent menu buttons
- `frontend/src/study.ts`, `analyse.ts`: bed off, right/wrong sounds
- `frontend/src/eula.ts`: boot bed
- `frontend/public/sound/*`: 17 shipped files as ogg and mp3
- `frontend/sound-src/*`: 18 raw ElevenLabs takes
- `scripts/build_sound.py`: encoding pipeline
- `backend/app/main.py`, `backend/tests/test_hardening.py`: audio MIME types and test
- `docs/SOUND_BRIEF.md`, `.kiro/specs/reveal-experience/requirements.md`: status and spec update

</details>
