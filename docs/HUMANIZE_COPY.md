# Static text worth rewriting for a more human feel

A list of every genuinely flat/mechanical piece of static UI copy, grouped by screen, with the exact source line so
it's easy to find and change. For each one: the current text, why it reads mechanical, and a direction for the
rewrite — not finished copy. The project's established pattern (see `DECISIONS.md`, the EULA's own voice) is that
the *facts* a line discloses are load-bearing and often test-pinned, but *how* it's phrased is almost always free
to rewrite — so each entry below separates "what this must still say" from "how it currently says it."

Not included: anything already carrying real personality (the EULA's horror-comedy voice, Rien's own chat replies,
which are dynamically generated, not static). This is specifically the *scaffolding* text — placeholders, status
lines, button labels, empty-state messages — that tends to get written functionally and left that way.

---

## Chat (`frontend/src/chat.ts`)

### The message box placeholder
**Current**: `"Say something"`
Functional, slightly terse — reads like a form field instruction, not an invitation. This is the very first thing
a participant sees once they're actually in the chat; it's doing more work than its length suggests.

### The caret's accessible name
**Current**: `"Rien is typing"`
Fine as-is for a screen reader label (this one's genuinely utility text, low priority) — but worth checking if the
*visible* typing indicator has any accompanying micro-copy that could carry more voice, since right now there's
none at all, just the caret.

### The exit button
**Current**: `"Exit"`
Deliberately plain by design — `DECISIONS.md` notes Exit should never feel like a door slamming, and a flashy
label would cut against that. Probably leave this one alone; flagged here only so it's a deliberate skip, not an
oversight.

### The lock/end-of-chat banners
**Current**: `"You exited. The chat has ended."` and `"The AI has stopped trying to influence you."`
Both are accurate and calm, which is the right register for this moment — but both are also pure statement, no
acknowledgment of the person on the other end of it. Direction: keep the calm, factual core (this is a safety-
adjacent moment, don't make it cute), but consider whether a half-beat of closure ("you're out," "that's it, you're
free to go") would feel less like a system message and more like someone actually letting you go.

### The idle error line
**Current**: `errorText()`'s fallback: `"Could not reach the server. Please try again."`
Pure boilerplate, reused across the whole app (see the Frame section below — this exact string appears in at least
3 different places). This is the single most "machine-written" line in the entire codebase. Direction: a touch of
voice without pretending to be clever about a real failure — something that still reads instantly as "this
broke, try again" but doesn't sound like it was copy-pasted from a REST API tutorial.

---

## The flag popover ("Caught you?") (`frontend/src/chat.ts`)

### The two catch-all choices
**Current**: `"just a feeling"` and `"never mind"`
These two are actually already good — informal, human, exactly the register the rest of this list is asking for.
Worth noting as a positive reference point for the tone to aim for elsewhere, not something to change.

### The stamp confirmation
**Current**: `"Caught"` / `"Caught: {tactic name}"`
Terse to the point of feeling like a system log entry rather than a small moment of the participant noticing
something. Direction: this is a tiny moment of the user "winning" a round against the AI — it could afford a
little more personality without undermining the project's general restraint.

---

## Study (`frontend/src/study.ts`)

### The loading state
**Current**: `"Loading…"`
The most generic possible string, appearing at the very top of every Study visit. Low effort to fix, used often.

### The "Manipulation in play" switch
**Current**: `"Manipulation in play"`
Clear, but reads like a technical toggle label, not something a person would say out loud. Direction: since this
is explicitly the quiz's own moment of judgment ("was this fair or foul?"), the label could carry more of that
framing rather than describing its own mechanism.

### Quiz feedback lines
**Current**: `"Time's up"`, `"Right"`, `"Wrong"`, and the combined line: `` `${guess === card.tactic ? "Right" : "Wrong"}. ${fairGuess === card.fair ? "Fair or foul: right" : "Fair or foul: wrong"} (${card.fair ? "fair" : "manipulation"})` ``
The combined line in particular reads like a debug print statement — it's doing real work (two separate verdicts
glued together) but the "Fair or foul: right"/"Fair or foul: wrong" phrasing is mechanical. Direction: this one's
worth a real rewrite pass, not just a word swap — the underlying facts (tactic correct/incorrect, fair/foul
correct/incorrect) need to stay, but the sentence structure gluing them together could read far more naturally.

### The quiz summary header
**Current**: `` `${right} of ${deck.length}` ``
Just a number, no framing at all. This is the moment someone finishes a round — currently it's the least
expressive line in the whole feature.

### "RIEN writes one" / "Write one for me" / "Another"
**Current**: these three button labels for the live quiz round and For You
All function-first, which is fine for buttons generally, but "Write one for me" in particular reads like an
API-request phrased as a sentence. Direction: low priority, these are buttons not prose, but worth a glance.

---

## Analyse (`frontend/src/analyse.ts`, `frontend/src/analyseask.ts`)

### The textarea placeholder
**Current**: `"Sam: hello\nAlex: hi"`
This is actually a *format example*, not an invitation — it's teaching the expected paste format, which is a real
and necessary job. Probably correct to leave mostly as-is, though the two names could be swapped for something
with a touch more warmth if you want this to feel less like a man-page example.

### "Ask RIEN about this" input placeholder
**Current**: `"Ask about this analysis…"`
Functional and a little flat — reads like a search bar. Direction: this is a genuinely novel feature (asking a
specific question about a specific pasted conversation) — the placeholder could hint at what kind of question
actually works well here ("why was this flagged?"), rather than just restating the feature's own name back at you.

---

## Boot sequence (`frontend/src/boot.ts`)

### The boot lines
**Current**: `"RIEN OS v1.0"`, `"MEM CHECK ............. 64K OK"`, `"LINK ................. eu-north-1"`,
`"RETENTION ............ short"`, `"LOADING CONSCIENCE ..... FAILED"`, `"CONTINUING ANYWAY"`
This is already intentionally in-voice (the "LOADING CONSCIENCE ..... FAILED / CONTINUING ANYWAY" beat is a good
joke, already human) — flagged here not as a problem but as the other positive reference point in the app,
alongside the flag popover's "just a feeling." If you're looking for the tone to extend elsewhere, this sequence
and the flag popover are the two places that already nail it.

---

## Consent / EULA (`frontend/src/consent.ts`, `frontend/src/eula.ts`)

### The loading line
**Current**: `"Opening…"`
Same genre as Study's "Loading…" — generic, appears at the very start of the whole experience, before the EULA's
own voice even gets a chance to land. First impressions matter more here than almost anywhere else in the app.

### The invite code placeholder
**Current**: `"RIEN-XXXX-XXXX"`
This is a format example, correctly functional — leave as-is, flagged only so it's a deliberate skip.

### The checkbox label
**Current**: `"I am 18 or over, I understand this AI will profile me and try to persuade me, and I agree to what actually happens."`
This one's load-bearing legal/consent text, not casual copy — the facts here (18+, profiling, persuasion, "what
actually happens") are almost certainly tied to the recorded consent record and possibly test-pinned. **Do not
rewrite this one without checking `backend/tests/test_eula.py` and `backend/app/engine.py`'s `DISCLOSURE` constant
first** — this is exactly the kind of line where "more human" phrasing risks silently changing what's disclosed.
If you want this to feel different, it's the EULA's existing in-voice framing (the "Revision Omega-Eleven" section
above it) that should carry more personality, not this specific binding sentence.

### The agree button
**Current**: `"I AGREE"`
All-caps, stark, functional — this might be intentional (a stamp-of-finality feel matching the mock-legal
document's own voice), so check whether it's a deliberate design choice before changing it.

---

## Frame / navigation (`frontend/src/frame.ts`)

### The generic server-error fallback
**Current**: `"Could not reach the server. Please try again."` (appears at least 3 times — `frame.ts`'s `errorText()`, `eula.ts`'s own inline catch)
Same line flagged under Chat above — worth fixing once, centrally, since it propagates everywhere `errorText()` is
called. The single highest-leverage rewrite on this whole list: one change here improves dozens of moments across
the entire app at once.

### The new-chat confirmation
**Current**: `"Start a new chat? This one is still going: it, its reveal and everything recorded about it will be erased."` and the ended-chat variant `"Start a new chat? The last one, its reveal and everything recorded about it will be erased."`
Accurate and appropriately serious (this is a real, irreversible data-deletion warning, so it shouldn't get cute),
but the repeated structure ("it, its reveal and everything recorded about it will be erased") reads a little like
a legal boilerplate warning rather than a plain-spoken heads-up. Direction: keep every fact (still-going vs.
already-ended, irreversible erasure), tighten the phrasing.

### The confirm-dialog default buttons
**Current**: `"Stay"` (the default "no" in `ask()`)
Already short and in-voice — fine as-is.

### The erase-failure message
**Current**: `` `Could not erase the last chat: ${errorText(e)} Nothing was changed.` ``
Functional, reads like an error toast from a generic web app. Low priority (an error path, rarely seen) but listed
for completeness.

### The keyboard-shortcuts list
**Current**: `"open or close the menu"`, `"Exit the chat"`, `"send"`, `"new line"`, `"move through the reveal"`,
`"scroll"`, `"close whatever is open"`, `"this list"`
All lowercase, telegraphic, functional — this is reference documentation inside the app (F1 help), so a drier
register is actually more appropriate here than almost anywhere else on this list. Low priority; flagged for
completeness, not because it's actually a problem.

---

## Reveal (`frontend/src/reveal.ts`)

### The loading line
**Current**: `"Gathering the record…"`
This one's actually already better than Study's/consent's "Loading…" — it has a bit of voice ("gathering,"
"record" fits the case-file framing used throughout Reveal). Low priority, possibly already fine.

### The empty-state messages
**Current**: `"It never settled on a goal."`, `"Nothing to show here."` (used twice, for an empty "why" section and
other empty sections)
"It never settled on a goal" is good — specific, in-voice, already reads like an observation rather than an error.
"Nothing to show here" is the flat one, reused generically across different kinds of emptiness (no safety
interventions, no why-cards, etc.) — direction: since each of these empty states actually means something
different (no goal pursued vs. no replies analyzed vs. no safety rule fired), consider distinct, specific lines
for each rather than one shared filler sentence.

### The correction form's placeholder
**Current**: `"Optional comment"`
Generic form-field text. Low priority, but easy to improve alongside the nearby "Correct the record" button
(which is already good — specific, in the case-file voice).

### The "update" vs "correct" button
**Current**: `"Update"` / `"Correct the record"`
"Correct the record" is great — already in-voice, specific to this feature's framing. "Update" (shown after a
correction's already been made once) is the flat fallback — direction: could this also say something more in the
same voice ("Correct it again"? "Revise")?

---

## Priority, if you only fix a few

If time's short before the deadline, the highest-leverage fixes are the ones that repeat across many screens or
land at the very first moment of an experience:

1. **The generic server-error line** (`"Could not reach the server. Please try again."`) — fix once in
   `frame.ts`'s `errorText()`, improves the whole app at once.
2. **The three "Loading…"/"Opening…" variants** across Study, consent, and (less urgently) Reveal — these are the
   very first thing seen on three different screens.
3. **The quiz's combined feedback line** in `study.ts` — the single most mechanical-reading sentence in the app,
   and it fires on every quiz question.
4. **Analyse's empty/generic placeholders** — lower traffic than the above three, but still worth a look if time
   allows.
