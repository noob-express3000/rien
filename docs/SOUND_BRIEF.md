# Sound brief for rien (for ElevenLabs)

This lists every sound the site needs: where it plays, what it should feel like, and a prompt you can paste into ElevenLabs.
The site already has simple synthesised stand-ins in `frontend/src/sound.ts`. Each row below says which one it replaces, so the files can be swapped in one by one.

## How the site sounds overall

- **Rien's side** sounds dark and close: low hum, dry clicks, a little too intimate.
- **Your side and Study** sound neutral and plain: soft, warm, unremarkable.
- **The reveal** is cold, like an evidence room: no warmth, just relays and a room tone.
- Nothing is loud, nothing is sudden, and nothing has a melody you would hum. Sound stays under the text.
- Everything has to work muted. Sound is off until the first tap (browsers require that), and the menu has a Sound on/off switch.

## Technical notes for every file

- Tool: ElevenLabs' **Sound Effects** generator (elevenlabs.io/app/sound-effects), not Text to Speech or Music. Paste
  the prompt as-is into the text box.
- Beds: turn **Loop** on. Effects: leave **Loop** off.
- Duration: set it if there's a field for it; if ElevenLabs only gives a slider or auto-picks a length, that's fine —
  closest available is good enough, I can trim either direction.
- ElevenLabs exports as MP3 by default. Download the MP3, and if there's an option for WAV take that too (gives a
  cleaner source to make the OGG from); otherwise MP3 alone is fine, I'll convert.
- Format needed in the end: **OGG (Opus) at 96 kbps**, plus an **MP3 at 128 kbps** fallback. 48 kHz, mono for effects, stereo for beds. You don't need to produce the OGG yourself — hand over whatever ElevenLabs gives you and I'll convert and fit both.
- Peak at **−6 dBFS**. Beds sit about **−24 LUFS**, effects about **−18 LUFS**. The page mixes them lower still. Don't worry about hitting these exactly — I'll normalize on my end.
- Loops must loop cleanly: same level and tone at the start and end, no fade, no click at the seam. Generate a bit longer than needed and I will trim at a zero crossing.
- Effects: no reverb tail longer than 0.5 s, and trim silence at the start to under 10 ms (so they land with the tap).
- Files go in `frontend/public/sound/`. File names are in the tables.
- No voices, no words, and no breathing in any file. Rien's "presence" is texture, not a person.
- If a generation comes back with something unwanted (a melody, a voice-like texture, drums), just regenerate — these
  prompts are meant to be pasted as-is, but a second or third take sometimes lands better than the first.

## Beds (music and atmosphere, looping)

| # | Place | File | Length | Loop | Atmosphere |
|---|---|---|---|---|---|
| B1 | Boot screen and the agreement | `bed-boot.ogg` | 30–45 s | yes | An old CRT warming up in a dark room. Mains hum, faint high whine, the odd tick. Still, and slightly wrong. |
| B2 | The chat (replaces the synth `drone`) | `bed-chat.ogg` | 60–90 s | yes | Warm on the surface, uneasy underneath. A soft low pad with a slow pulse just under hearing; very little movement. |
| B3 | The chat, later turns (optional) | `bed-chat-deep.ogg` | 60–90 s | yes | The same pad as B2, a little lower and closer, with a faint second tone. Crossfaded in as the chat goes on. |
| B4 | The reveal | `bed-reveal.ogg` | 45–60 s | yes | A cold evidence room. Air handling, fluorescent buzz, distant relay clicks. No pad, no warmth. |
| B5 | Study and the tutor | `bed-study.ogg` | 60–90 s | yes | A late-night study room. Soft room tone, very quiet warm keys or a muted Rhodes chord every 10–15 s. Calm and neutral. |
| B6 | Analyse | `bed-analyse.ogg` | 60–90 s | yes | Instrumental, minimal, a faint repetitive beat underneath — not a melody you'd hum, closer to a patient pulse. The one deliberate exception to "no melody you would hum": Analyse isn't a persuasion space, so this constraint is relaxed here on purpose. |

If you add B3, the reveal must say so (one line on the "How it worked" page, e.g. "The background sound got lower and closer as the chat went on."). A sound that changes your mood without telling you is itself a persuasion technique, and this site discloses every technique it uses.

### Prompts for the beds

Use ElevenLabs' **Sound Effects** tool (elevenlabs.io/app/sound-effects). For each one: paste the prompt, turn the
**Loop** toggle on, set **Duration** close to the seconds given (or leave it on auto and trim later).

**B1 — `bed-boot.ogg`, 35 s**
```
Old CRT television warming up and idling in a dark room. Low 50 Hz mains hum, faint high flyback whine, occasional
soft electrical tick. No music, no voices. Flat and still.
```

**B2 — `bed-chat.ogg`, 75 s**
```
Dark ambient synth pad, low and warm, slightly detuned. Very slow sub-audible pulse, around 50 bpm. Calm on the
surface, quiet unease underneath. No melody, no drums, no vocals.
```

**B3 — `bed-chat-deep.ogg` (optional), 75 s**
```
Same warm low synth pad as a dark ambient chat drone, pitched lower and closer, with one faint dissonant tone a minor
second above. Same slow sub-audible pulse. No melody, no drums, no vocals.
```

**B4 — `bed-reveal.ogg`, 50 s**
```
Cold, empty evidence room at night. Air conditioning hiss, faint fluorescent buzz, distant occasional relay clicks.
No music, no pad, no vocals. Clinical and sterile.
```

**B5 — `bed-study.ogg`, 75 s**
```
Quiet late-night study room tone. Soft room tone, one gentle muted electric piano chord every 10 to 15 seconds. Calm
and warm. No drums, no vocals, nothing melodic beyond the single chords.
```

If you add B3, the reveal must say so (see the note below the table).

**B6 — `bed-analyse.ogg`, 75 s. Tool: Eleven Music (not Sound Effects) — this is the one bed with real instrumentation and a beat, by design.**
```
Instrumental, minimal, atmospheric. A faint, slow, repetitive percussive pulse underneath — simple and memorable,
like a heartbeat or a clock, not a full drum pattern. One sparse instrument carries a short, understated motif
that repeats quietly without building or resolving — no chorus, no key change, no build-up or climax. Patient
and investigative, like someone reading something carefully, looking for what's really being said. Quiet
throughout, nothing rises above a low, consistent level. No vocals, no lyrics.
```
If the first take is too melodic or busy, regenerate asking for "quieter," "fewer notes," "longer gaps between
the beat" — not "simpler," which can read as fewer instruments rather than less presence.

## Effects (one-shots)

Quick reference, then a full copy-paste prompt for each below. Same tool (elevenlabs.io/app/sound-effects), **Loop OFF**
for every one of these, set **Duration** to the length given (or close to it; a one-shot that comes back slightly long
just gets trimmed).

| # | Place | Replaces | File | Length |
|---|---|---|---|---|
| E1 | Boot text appearing, and the rewind | `tick` | `fx-tick.ogg` | 30–60 ms |
| E2 | Rien's reply arrives (also tutor and quiz replies) | `reply` | `fx-reply.ogg` | 150–300 ms |
| E3 | You flag a message | `stamp` | `fx-flag.ogg` | 150–250 ms |
| E4 | Exit (the "The door closes." veil) | new | `fx-exit.ogg` | 0.8–1.2 s |
| E5 | The reveal opens, and the score | `sting` | `fx-reveal.ogg` | 1–2 s |
| E6 | Moving between reveal pages (arrows, dots, swipe) | new | `fx-page.ogg` | 60–120 ms |
| E7 | Menu buttons and switches | `click` | `fx-click.ogg` | 20–50 ms |
| E8 | The menu opens or closes | new | `fx-menu.ogg` | 150–250 ms |
| E9 | The "This ends the chat" prompt | new | `fx-ask.ogg` | 200–300 ms |
| E10 | Something failed (network, rate limit) | new | `fx-error.ogg` | 200–400 ms |
| E11 | Study unlocks (end of the reveal) | new | `fx-unlock.ogg` | 300–500 ms |
| E12 | A quiz answer is right / wrong (optional) | new | `fx-right.ogg`, `fx-wrong.ogg` | 150–250 ms |

**E1 — `fx-tick.ogg`, 40 ms**
```
A single dry mechanical teletype or typewriter key tick. Very short, close-miked, no reverb, no ring, no resonance
tail. Just the hard, dry impact of the mechanism, nothing else. Mono.
```

**E2 — `fx-reply.ogg`, 220 ms**
```
A soft, low electronic terminal blip, a single muted note like an old computer or modem receiving one line of data.
Short attack, short decay, no sustain, no reverb tail. Warm but plain, not bright or chime-like, not a notification
sound. Mono.
```

**E3 — `fx-flag.ogg`, 200 ms**
```
A rubber stamp pressed firmly onto paper on a wooden desk. One single dull, soft thud, felt more than heard, with the
faint papery rustle of the impact. No ring, no metallic resonance, no reverb tail. Close mic, intimate. Mono.
```

**E4 — `fx-exit.ogg`, 1 s**
```
An old CRT television switching off. A descending electrical whine that drops in pitch quickly, like the picture
collapsing to a single bright dot, ending in one soft, quiet pop, then true silence. No music, no voices, no drawn-out
reverb. Mono.
```

**E5 — `fx-reveal.ogg`, 1.5 s**
```
A cold, clinical cinematic sting. One low, muted, non-musical impact hit with almost no ring, followed immediately by
a single long, thin, cold sustained sine tone that fades out slowly and completely by the end. Ominous and clinical,
not triumphant or heroic, no rising melody, no drums, no choir, no brass. Mono.
```

**E6 — `fx-page.ogg`, 90 ms**
```
A single heavy electrical relay click, like a slide projector advancing one frame, or a large mechanical switch being
thrown. Short, dry, solid, with a slight mechanical thunk. No reverb tail, no ring. Mono.
```

**E7 — `fx-click.ogg`, 35 ms**
```
A tiny, soft plastic switch click, like a small push-button on an old remote control or keyboard. Very short, quiet,
close-miked, no reverb, no resonance. Understated, not a loud mechanical keyboard clack. Mono.
```

**E8 — `fx-menu.ogg`, 200 ms**
```
A very short burst of soft television static or white noise that swells up quickly and cuts off cleanly, like an old
CRT briefly losing signal. Quiet, retro, textured, no tone or pitch to it, no melody. Mono.
```

**E9 — `fx-ask.ogg`, 250 ms**
```
Two soft, low synthesizer notes played one after another, the second note lower in pitch than the first. Muted, short,
calm and questioning in feel, like a gentle "hmm?" rather than a warning or an alarm. No harsh attack, no reverb tail,
no melody beyond the two notes. Mono.
```

**E10 — `fx-error.ogg`, 300 ms**
```
A short crackle of electrical static interference, like an old retro television briefly losing its signal. Quiet,
textured, irregular, no clean tone or beep anywhere in it, no melody, no alarm sound. Mono.
```

**E11 — `fx-unlock.ogg`, 400 ms**
```
A small metal latch or lock opening softly. One single warm, soft click followed by a short, gentle metallic
resonance that fades quickly. Plain and satisfying, not triumphant, not a cash-register or success-chime sound. Mono.
```

**E12a — `fx-right.ogg`, 200 ms**
```
A single soft, rising marimba note. Short, muted, mellow wooden tone, pitch rising gently from start to end. Calm and
quietly positive, not a cheerful jingle, not a fanfare, no reverb tail. Mono.
```

**E12b — `fx-wrong.ogg`, 200 ms**
```
A single soft, dull wooden knock or block tap. Short, muted, low-pitched, flat in tone, no ring, no resonance tail.
Neutral and quiet, not a buzzer, not a harsh or negative-sounding alarm. Mono.
```

## Rules the sounds must keep

- **No flashing pairs:** a sound that comes with a visual effect must not repeat more than 3 times a second (the site keeps visuals under that limit).
- **No jump scares:** nothing above the bed level by more than 12 dB.
- **The typing ticks (E1)** play on every third character at most, so they never become a buzz.
- **Sound never carries information you cannot get otherwise.** Every sound pairs with something on screen.

## Status

The files are wired in. `frontend/src/sound.ts` loads them from `/sound/` after the first tap (Ogg Opus where the browser plays it,
MP3 otherwise) and plays them through the same master volume and mute switch as before. The synthesised sounds stay as the fallback: if
a file is missing or fails to decode, the synth plays (or nothing, for sounds that never had one). A one-shot never waits for a file.

Shipped in `frontend/public/sound/` (each as `.ogg` and `.mp3`):

- Effects (mono): `fx-tick`, `fx-reply`, `fx-flag`, `fx-exit`, `fx-reveal`, `fx-page`, `fx-click`, `fx-menu`, `fx-ask`, `fx-error`,
  `fx-unlock`, `fx-right`, `fx-wrong`.
- Beds (stereo, looped without a seam): `bed-boot` (on the agreement), `bed-chat`, `bed-chat-deep` (crossfaded in from turn 8),
  `bed-reveal`, `bed-study`, `bed-analyse`.

`bed-study` (Study, crossfaded in over 3 s) is shipped too. Study has no persuasion, so the reveal's sound disclosure does not cover it.

`bed-analyse` (Analyse, crossfaded in over 3 s) is shipped as well. It is the one bed made with Eleven Music: real instrumental music with a faint
beat, the deliberate exception to "no melody you would hum". The take is about 3 minutes long (the brief asked for 75 s), so its files are
2.3 MB (Ogg) and 2.9 MB (MP3). Analyse has no persuasion, so the reveal's sound disclosure does not cover it.

Because `bed-chat-deep` is used, the last page of the reveal says so: "The background sound got lower and closer as the chat went on."

The raw ElevenLabs takes live in `frontend/sound-src/` (not served or built). The second boot take (`Old_CRT_television_w_#1`, 15 s)
is unused. To regenerate the shipped files: `python scripts/build_sound.py` (needs ffmpeg on PATH, the `imageio-ffmpeg` package, or
`FFMPEG=/path/to/ffmpeg`); `python scripts/build_sound.py --check` prints each file's length, peak, loudness and loop seam.
