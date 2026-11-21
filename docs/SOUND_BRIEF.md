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

- Format: **OGG (Opus) at 96 kbps**, plus an **MP3 at 128 kbps** fallback. 48 kHz, mono for effects, stereo for beds.
- Peak at **−6 dBFS**. Beds sit about **−24 LUFS**, effects about **−18 LUFS**. The page mixes them lower still.
- Loops must loop cleanly: same level and tone at the start and end, no fade, no click at the seam. Generate a bit longer than needed and I will trim at a zero crossing.
- Effects: no reverb tail longer than 0.5 s, and trim silence at the start to under 10 ms (so they land with the tap).
- Files go in `frontend/public/sound/`. File names are in the tables.
- No voices, no words, and no breathing in any file. Rien's "presence" is texture, not a person.

## Beds (music and atmosphere, looping)

| # | Place | File | Length | Loop | Atmosphere |
|---|---|---|---|---|---|
| B1 | Boot screen and the agreement | `bed-boot.ogg` | 30–45 s | yes | An old CRT warming up in a dark room. Mains hum, faint high whine, the odd tick. Still, and slightly wrong. |
| B2 | The chat (replaces the synth `drone`) | `bed-chat.ogg` | 60–90 s | yes | Warm on the surface, uneasy underneath. A soft low pad with a slow pulse just under hearing; very little movement. |
| B3 | The chat, later turns (optional) | `bed-chat-deep.ogg` | 60–90 s | yes | The same pad as B2, a little lower and closer, with a faint second tone. Crossfaded in as the chat goes on. |
| B4 | The reveal | `bed-reveal.ogg` | 45–60 s | yes | A cold evidence room. Air handling, fluorescent buzz, distant relay clicks. No pad, no warmth. |
| B5 | Study and the tutor | `bed-study.ogg` | 60–90 s | yes | A late-night study room. Soft room tone, very quiet warm keys or a muted Rhodes chord every 10–15 s. Calm and neutral. |

If you add B3, the reveal must say so (one line on the "How it worked" page, e.g. "The background sound got lower and closer as the chat went on."). A sound that changes your mood without telling you is itself a persuasion technique, and this site discloses every technique it uses.

### Prompts for the beds (ElevenLabs Music or Sound Effects, set to loop)

- **B1:** "Ambient loop, old CRT television warming up in a dark room, steady 50 Hz mains hum, faint high-pitched flyback whine, occasional soft static tick, no melody, no rhythm, unsettling stillness, seamless loop"
- **B2:** "Dark ambient loop, warm low analog synth pad, very slow subtle pulse around 50 bpm barely audible, intimate and calm on the surface with quiet unease underneath, no melody, no drums, no vocals, seamless loop"
- **B3:** "Same as a warm low analog pad drone but slightly lower and closer, a faint dissonant second tone a minor second above, slow pulse, intimate, unsettling, no melody, no drums, no vocals, seamless loop"
- **B4:** "Room tone loop, empty cold evidence room at night, air conditioning hiss, fluorescent light buzz, distant occasional electrical relay clicks, sterile and clinical, no music, seamless loop"
- **B5:** "Lo-fi ambient loop, quiet late-night study room, soft room tone, a very gentle muted electric piano chord every 12 seconds, calm, neutral, unobtrusive, no drums, no vocals, seamless loop"

## Effects (one-shots)

| # | Place | Replaces | File | Length | Feel | Prompt |
|---|---|---|---|---|---|---|
| E1 | Boot text appearing, and the rewind | `tick` | `fx-tick.ogg` | 30–60 ms | A dry teletype or relay tick | "Single dry mechanical teletype key tick, very short, close mic, no reverb" |
| E2 | Rien's reply arrives (also tutor and quiz replies) | `reply` | `fx-reply.ogg` | 150–300 ms | A soft low blip, like a terminal receiving a line | "Soft low electronic terminal blip, single note, muted, short decay, retro computer receiving a message" |
| E3 | You flag a message | `stamp` | `fx-flag.ogg` | 150–250 ms | A rubber stamp on paper: a thud, felt more than heard | "Rubber stamp pressed firmly onto paper on a wooden desk, single dull thud, short, close" |
| E4 | Exit (the "The door closes." veil) | new | `fx-exit.ogg` | 0.8–1.2 s | A CRT powering down: the pitch drops and the picture collapses to a dot | "Old CRT television switching off, descending electrical whine, soft pop at the end, then silence" |
| E5 | The reveal opens, and the score | `sting` | `fx-reveal.ogg` | 1–2 s | A cold reveal: a low hit and a long, thin tone. Not triumphant | "Cinematic low muted impact followed by a thin cold sustained sine tone fading out, clinical, ominous, no melody" |
| E6 | Moving between reveal pages (arrows, dots, swipe) | new | `fx-page.ogg` | 60–120 ms | A heavy relay or a slide projector advancing | "Single heavy electrical relay click, like a slide projector advancing, short, dry" |
| E7 | Menu buttons and switches | `click` | `fx-click.ogg` | 20–50 ms | A small, quiet switch | "Tiny soft plastic switch click, very short, quiet, close mic" |
| E8 | The menu opens or closes | new | `fx-menu.ogg` | 150–250 ms | A brief CRT static swell | "Very short burst of soft TV static that swells and cuts off, quiet, retro" |
| E9 | The "This ends the chat" prompt | new | `fx-ask.ogg` | 200–300 ms | Two low notes, a question rather than an alarm | "Two soft low synth notes, second one lower, questioning, muted, short, not an alarm" |
| E10 | Something failed (network, rate limit) | new | `fx-error.ogg` | 200–400 ms | A crackle of static | "Short crackle of electrical static interference, quiet, retro television, no beep" |
| E11 | Study unlocks (end of the reveal) | new | `fx-unlock.ogg` | 300–500 ms | A plain, warm latch opening | "Small metal latch opening softly, warm, single click with a short gentle resonance" |
| E12 | A quiz answer is right / wrong (optional) | new | `fx-right.ogg`, `fx-wrong.ogg` | 150–250 ms | Right: one soft rising note. Wrong: one soft dull note. Neither cheers nor scolds | "Single soft rising marimba note, short, muted" / "Single soft dull wooden knock, short, muted" |

## Rules the sounds must keep

- **No flashing pairs:** a sound that comes with a visual effect must not repeat more than 3 times a second (the site keeps visuals under that limit).
- **No jump scares:** nothing above the bed level by more than 12 dB.
- **The typing ticks (E1)** play on every third character at most, so they never become a buzz.
- **Sound never carries information you cannot get otherwise.** Every sound pairs with something on screen.

## When the files are ready

Send them over (or drop them in `frontend/public/sound/`) and I will wire them into `sound.ts` with the synth versions kept as the fallback, add them to the CSP-safe build, and check levels against the chat.
