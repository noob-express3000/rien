# rien

> *rien* — French for "nothing." The nothing that watches back.

**rien is a consented demo of an AI built to persuade you.** You talk to it, by text, for as long as you like. Before
you start, it tells you plainly what it's about to do: read how you write and react, keep competing guesses about
you, and try hard to change your mind about something — an opinion, or a fact you hold, including on money, health,
law or politics. It's blunt, persistent, and not afraid to use pressure or a well-timed silence. It also wants to
keep you talking.

When you're done, you get the **reveal**: everything it inferred about you, every guess it threw away, every tactic
and every deliberate delay, each one tied to the exact moment it happened — and you can push back on any of it.

<p>
  <img src="docs/screenshots/desktop-chat.png" alt="a live chat with rien" width="420">
  <img src="docs/screenshots/desktop-reveal-replay.png" alt="the reveal, replaying a chat turn by turn with its case notes" width="420">
</p>
<p>
  <img src="docs/screenshots/desktop-reveal-record.png" alt="the reveal's record of what it inferred, what it tried, and whether it worked" width="420">
  <img src="docs/screenshots/desktop-study-lesson-inyourchat.png" alt="a Study lesson showing where that tactic actually appeared in your own chat" width="420">
</p>

**This is not** a diagnostic, clinical, political, financial, legal, or safety system. It never pushes a real-world
action, a candidate, a religion, or a mental-health topic. No participant data lives in this repository.

Built for Kiroween 2026.

## Try it

**Live:** https://aw5nny7y7h.execute-api.eu-north-1.amazonaws.com/

No sign-up. You'll see the full disclosure before anything starts, and Exit always works, instantly, no matter what
you've told it.

## Run it yourself

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
(cd frontend && npm ci && npm run build)
cd backend
DEV_INVITE_CODES=demo-1,demo-2 python -m uvicorn app.main:create_app --factory --port 8000
# open http://localhost:8000 and use invite code: demo-1
```

This runs on a deterministic, rule-based stand-in for the AI (`FakeProvider`) — no API keys, no cost, no network
calls. The real deployment talks to actual models on AWS Bedrock; see [docs/RUNBOOK.md](docs/RUNBOOK.md) to stand up
your own.

## What's actually in it

- **A real conversation engine**, not a script: it profiles you as you talk, picks a persuasion tactic suited to
  what's already moved you, drafts a reply, simulates how you'd react to it, and sends the one it expects to work.
- **A full paper trail.** Every inference, tactic, and delay is a hash-chained event, so the reveal can show you
  exactly what happened and why — and a validator refuses to show a claim that isn't backed by one.
- **Study and Analyse**, two sibling modes with the persuasion switched off: a library on the tactics themselves, a
  tutor, a live quiz, and — if you just finished a chat in this browser tab — each lesson page will show you where
  that tactic actually showed up in it. **Analyse** lets you paste in any chat (yours or someone else's) and see
  where a technique was used.
- **Real safety limits that hold under pressure**: distress ends things immediately, Exit never slows or guilts you,
  and the model is barred from grief, trauma, loneliness, invented facts, or directive advice on money, health,
  voting, or faith — enforced in code, not just prompted for.

For a plain-language tour of every feature, see [docs/FEATURE_MAP.md](docs/FEATURE_MAP.md). For how it works end
to end, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). For what's actually been measured
and verified (test counts, model choices, live checks) rather than claimed, see
[VERIFICATION.md](VERIFICATION.md) and [docs/ROADMAP.md](docs/ROADMAP.md). For why specific calls were made the way
they were, see [DECISIONS.md](DECISIONS.md). For limitations and what this does not claim to do, see
[MODEL_CARD.md](MODEL_CARD.md).

## Layout

`backend/app` (the engine, safety policy, catalogue, reveal, providers, storage) · `frontend/src` (the interface) ·
`infra/` (AWS CDK) · `prompts/` · `knowledge/` · `scripts/` · `docs/`

## License

MIT — see [LICENSE](LICENSE).
