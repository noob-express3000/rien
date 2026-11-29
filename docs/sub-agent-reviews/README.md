# Sub-agent review history

These are real review documents produced during this project's build, by a dedicated semantic-review sub-agent
checking another sub-agent's delegated work before it merged — part of the delegation pattern described in
`docs/KIRO_WRITEUP_TEMPLATE.md` §4.5 and `docs/KIRO_WRITEUP_DRAFT_FULL.md` §4.5. Kept here, verbatim, as evidence
of that pattern actually catching real problems, not as a claim made without a receipt.

Each is a first-pass review of a feature branch before merge; some findings here were fixed in a later commit on
the same branch, others were fixed in a follow-up PR. Read alongside `DECISIONS.md` and the pull request history
for the full before/after story of any specific finding.

- `task-board-psychometrics/` — two reviews of the need-for-cognition/need-for-consistency board feature.
- `task-corner-trigger-analyse-chat/` — review of the shared fixed-corner trigger UI pattern, used by Analyse,
  Study's tutor, and Rewind's replay controls.
- `task-engagement-variety/` — two reviews of the engagement-move rotation fix (the "RIEN is flat" issue); the
  second found the placeholder-echo check was a permanent no-op due to a field that was never populated.
- `task-model-read-susceptibility/` — two reviews of the susceptibility-reading feature that steers move ranking.
- `task-owner-feedback-ui-pass/` — review of the large menu/Reveal/Study/Analyse redesign pass; flagged the
  fair-vs-manipulation disclosure bug (Reveal claiming "0 of N correct" against an always-null guess) and an
  unattended-live-round cost risk, both fixed in the same branch's next commit.

Not included: the raw `task.json`/`context.json`/`features/*.json` working files for each task (scratch
coordination state, no narrative value).

- `standalone/` — reviews written as their own document rather than inside the `.agents/` task structure above,
  run directly by the orchestrator rather than as part of a delegated task:
  - `2026-11-26-224308-pr-wire-sound-files.md` — the sound-disclosure-line bug (a line claiming the background
    sound deepened, shown even when it hadn't), caught here before merge.
  - `2026-11-28-122712-pr-owner-feedback-ui-pass.md` — the large menu/Reveal/Study/Analyse redesign pass review.
  - `2026-11-28-135916-pr-feat-tactic-parity-5-labels.md` — review of bringing 3 of 5 new Analyse-only technique
    labels into Rien's own engine as real moves; caught the new playbook entries' overly common signal words
    before merge.
  - `2026-11-28-151550-pr-fix-reveal-replay-chat-lock-analyse-colour.md` — review of the Reveal replay/exit-banner/
    Analyse-colour fix pass (approved as-is).
