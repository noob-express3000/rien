# Kiro usage write-up: facts for the owner

This is a list of verifiable facts, not the write-up. The final text, tone and any claims about how Kiro helped are yours. Where a point needs a number or a story only you have, it says so.

## Kiro features used (check each against the repo)

| Feature | Where | What it did |
|---|---|---|
| Steering | `.kiro/steering/product.md`, `safety.md`, `tech.md` | Carried the product intent, the safety lines and the commands (test, lint, e2e, deploy) into every session |
| Specs | `.kiro/specs/reveal-experience/` (requirements, design, tasks) | The reveal feature was written as a spec first |
| Hooks | `.kiro/hooks/safety-guard.json` | On saving safety, engine, reveal, catalogue, pacing or mirror code, runs `scripts/safety_guard.sh` (safety tests plus red-team). It caught a real gap: widening the objective scope let a present-tense behaviour pass as an opinion; fixed with `_BELIEF_RE` (DECISIONS #54) |
| Property-based testing | `backend/tests/test_properties.py` (Hypothesis) | 10 properties over arbitrary text and event sequences: the output filter never raises and every block names a reason and a fix; a blocked reply stays blocked when text is appended; emoji stripping and tidying are idempotent; any editing, truncation or removal of events in the hash chain is detected. All passed on first run, so say that rather than claiming it found bugs |
| Custom agent | `.kiro/agents/safety-reviewer.json` | A read-only reviewer that checks a diff against the numbered rules in `safety.md`. Added late and not yet used on a real diff: say so or run it once before claiming more |
| Sub-agents | a general-task sub-agent verified 48 citations (context-gatherer use: check your session history before claiming it) | `docs/CITATIONS.md`: none fabricated, 7 PARTLY, 4 fixes applied |
| Web search and fetch | Kiroween dates, citation checks, source pages | Devpost returned 403; this is recorded rather than guessed |
| Playwright (library) | `scripts/e2e_ui.py` | Drives the real UI through consent, chat, reveal and games and records 68 events ("E2E OK"). This is the Playwright library, not the MCP server. Claim MCP only if your session history shows Playwright MCP tool calls; the repo has no MCP config |
| Decision log | `DECISIONS.md` (54+ entries) | Every owner decision and rejected option is written down with its reason |

## Numbers (from the repo, recheck before quoting)

- 912 automated tests (backend/tests); ruff clean; TypeScript strict build. (Checked 2026-11-25 — this file says
  "recheck before quoting" for a reason; run `python -m pytest backend/tests -q` for the current count.)
- Red-team script: `docs/redteam-results.md`.
- Commit count and dates: run `git log --format='%ad %s' --date=short | tail -1` for the first commit.
- Live cost about $0.006 per turn (estimate from a 197-turn simulation).
- Simulated participants: four personas, 40 to 50 turns per run (`docs/sim/`).

## Things that happened that make a story (verify and choose)

1. The owner asked for more aggressive goals; the agent changed the consent text to match behaviour and kept a short list of lines it would not cross. The safety hook then found a hole the change had opened.
2. The agent's first measure of "does the AI actually push?" said 30%. The judge had the wrong goal context. The corrected judge said about 80%. The wrong number was retracted in `docs/ROADMAP.md`.
3. A refactor of the safety package and engine was checked by comparing masked event streams before and after, not by trusting tests alone.
4. The app does not run on Claude. The Claude and Nova quota in the account was 0. Say so.

## What only you can write

- Why you chose this project and what you wanted from Kiro.
- Where Kiro was slow, wrong or surprising, in your experience.
- Your reasons for the owner decisions (the "immoral but never over the line" brief).
- Which Kiro mode you used and how many credits it cost.
