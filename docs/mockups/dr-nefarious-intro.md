# Dr. Nefarious: series bible + intro (draft)

Nothing here is built into rien yet. This is a brief for you (ElevenLabs / a video tool) and for the player we will build.

## The idea
Every grim project is an "Experiment" from **Dr. Nefarious' Laboratories**. rien is **Experiment No. 001: THE MANIPULATOR**.
The intro is the same every time, only the title card changes. That is what makes it a series.

## The 8-second intro (script)
| Time | Picture | Sound |
|---|---|---|
| 0.0 | Black. | Low rumble, distant thunder. |
| 0.6 | Lightning flash reveals a green-lit lab: bubbling flasks, cables, a CRT. | Thunder crack, bubbling, electrical hum. |
| 1.6 | A silhouette in a lab coat and goggles raises both arms at a console. | Doctor (low, theatrical): "Finally... the machine learns to persuade." |
| 3.2 | Doctor throws head back. | Evil laugh, building: "Mwahahaha... mwahahahaHA..." |
| 5.0 | The laugh breaks. He doubles over. | Wheezing, a long coughing fit, a flask beeps in sympathy. |
| 6.4 | He straightens, fixes his goggles. | Doctor, hoarse: "...Ahem. Experiment number one." |
| 7.0 | Title slams in over the CRT glow: **DR. NEFARIOUS PRESENTS: RIEN**. | Heavy hit, then silence. |
| 8.0 | Cut to the rien boot screen. | Boot beeps. |

## ElevenLabs
**Voice (Voice Design prompt):**
"A theatrical middle-aged male villain, low and gravelly, slightly nasal, like a mad scientist in an old horror film. Relishes every word. Slightly out of breath."
Do not clone a real person's voice. Use a designed or library voice and check the licence on your plan for commercial/hackathon use.

**Text to speech (one take, keep the tags if your model supports them; Eleven v3 does support audio tags, check the model you pick):**
```
[low, theatrical] Finally... the machine learns to persuade.
[laughs evilly] Mwahahaha... mwahahahaHA...
[coughs violently] [wheezing]
[hoarse] ...Ahem. Experiment number one.
```
If tags are not supported, generate these as separate clips and stitch them: line 1, laugh, cough, line 2.

**Sound effects (one prompt each):**
1. "Distant thunder rumble building to a loud crack, dark atmosphere", 3 s
2. "Mad scientist laboratory ambience: bubbling liquids, electrical buzzing, low hum", 8 s loop
3. "Man doubling over in a long coughing and wheezing fit after laughing", 2 s (if the voice take is weak)
4. "Heavy cinematic title hit with a short reverb tail", 1 s
5. "Old computer boot beeps, short", 1 s

## Video
**Superseded:** use the three clip prompts in `intro-video.md` (no green, written for weak video models). The prompt below is the old one.

ElevenLabs is audio-first. Check whether your plan has video; otherwise use any video generator with this prompt, then lay the audio over it:
"Dark mad scientist laboratory, green glow, bubbling flasks, cables, a CRT monitor, lightning flash, silhouette of a doctor in goggles raising his arms, then laughing and doubling over coughing. Retro horror-comedy, 8 seconds, 16:9, no text."
Alternative: I draw the intro in code (pixel-art lab, lightning, silhouette animation) and you supply only the audio. That is smaller, sharper on the CRT, and works offline.

## Technical constraints (these matter)
- **File size:** the site is served through Lambda and API Gateway, which cap responses at about 6 MB. Keep the video under about 3 MB (720p, 8 s, H.264, no audio track if you play the audio separately) or use the code-drawn version.
- **Sound:** browsers block audio until the visitor clicks. Start on the existing "Begin" click, or play the picture silently first.
- **Annoyance:** play it once per session, add a visible SKIP button, remember mute, and skip it when the visitor has "reduced motion" set.
- **Series template:** title card text is the only thing that changes per project ("EXPERIMENT No. 00X: NAME").
