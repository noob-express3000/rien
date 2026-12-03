# Devpost submission draft

Polished from the owner's own draft (2026-12-02). Facts checked against the repo where I could; one correction
flagged below. The spend figures ($200 credit, $98 on simulations) are the owner's own numbers, not something in
the repo to verify — kept as written.

## Inspiration

I'd only been seriously interested in AI for a short time. At first I didn't think it was going anywhere — I've
been proven wrong since. About a year ago I had an interaction with one of Meta's roleplay chatbots and noticed it
would say almost anything to keep the conversation going. I'm not making a serious claim about that model
specifically, but it got me wondering how good an AI could actually be at persuasion, and the question pulled me
toward understanding human behavior more than toward building a product. I started taking notes. I knew early on
this would be expensive to build properly — the real difficulty wouldn't be writing persuasive lines, it would be
alignment: keeping the model honest about what it was inferring instead of just guessing and asserting.

## What it does

RIEN is a consented demonstration of AI persuasion. After you agree to exactly what it will do, you talk to it by
text, and it works out a goal from what you say — an opinion you state directly, or one it infers from how you
write. Either way, it decides what to nudge you toward, and pursues it using tactics drawn from a curated knowledge
base of documented persuasion techniques and human response patterns, chosen for whatever has actually worked on
you so far in the conversation. Afterward, you get the reveal: every inference it made, every tactic it used, and
every delay it chose, each tied to the moment it happened, so you can check its work rather than take its word for
it. I'm not a psychology expert — this is built by someone learning the subject while building the thing that
demonstrates it, with real citations checked against primary sources rather than just asserted.

## The design (Costume Contest)

RIEN is meant to feel like a terminal that is quietly watching you, and the interface carries that on purpose. It
opens on a black screen with a headphones warning and a single tap to begin. A glitch-eyed mask flashes up with a
static-into-tone sting, then a CRT boot sequence runs into a black-and-white intro from Dr. Nefarious with one red
glow. The whole thing is a phosphor-style screen: graphite background, green for you, amber for RIEN, red only for
danger. There are 19 colour themes, a sound layer that deepens as a chat goes on, and replies that arrive on a delay
because RIEN is deliberately making you wait.

The spookiness does a job. The unease is the demo: you are warned exactly what it will do and it still works a
little. The same screen then turns into the reveal, where every guess and tactic is laid out turn by turn, so the
atmosphere gives way to something plain and checkable. The design also follows the safety rules. Nothing flashes more
than three times a second, Motion and Sound can each be switched off, and Exit is always visible.

## How we built it

The app runs on AWS: Lambda, API Gateway, DynamoDB, S3, all behind CDK. It's also my entry into the Kiroween
hackathon, which doubled as the actual place I learned agentic development — I didn't understand nearly as much
about this kind of workflow going in as I do now.

The entire app was built using Kiro, in a human-in-the-loop workflow. Kiro could check its own visual output for
coherence, which surprised me, but it was still my job to catch the bugs and bad user experiences that slipped
through — reading its own screenshots isn't the same as using the thing. I gave Kiro IAM access to my AWS account
because I don't have a deep handle on cloud infrastructure myself; it abstracted away the parts I'd have otherwise
had to learn the hard way just to ship.

## Challenges we ran into

My own machine can't handle a modern dev workload. Kiro Web let me do serious chunks of this build from a phone;
without that I think I'd have quit. The $200 in promotional AWS credit mattered too — about $98 of it went into
simulated conversations that surfaced real problems with RIEN's behavior: shallow replies, and a tendency to
recite the same example phrasing it had been given almost word for word instead of generating something new. Both
got fixed by rewriting the move library and the writer's own rules, not by patching the symptom.

## Accomplishments that we're proud of

A real, citation-checked library of persuasion tactics and human response patterns that RIEN actually draws from —
not a hardcoded script, but a knowledge base with sources behind it that the engine selects from based on what's
moved the person it's talking to.

*The move library (`knowledge/moves.json`) currently holds 174 moves, grown from 154 at launch as new tactic
families were added — worth stating as a number, just checked against the actual file rather than copied from an
older draft.*

## What we learned

[Needs your own voice — a placeholder answer here would be worse than leaving it visibly unfinished. Concretely,
from what's in the repo: this was a crash course in why alignment is hard in practice, not in theory — the two real
failure modes you hit and fixed (shallow replies, verbatim recitation of example lines) are exactly the kind of
thing that's invisible in a demo and only shows up once you throw real volume at a model. You also learned agentic
development itself: how to delegate a non-trivial build to an AI collaborator without losing the ability to catch
what it got wrong, and when to trust its own self-checks versus when you had to be the one to actually look.]

## What's next for RIEN

Fine-tuning a model, or training one from scratch, specifically for persuasion — to find out, under controlled and
consented conditions, how good an AI system can actually get at this.
