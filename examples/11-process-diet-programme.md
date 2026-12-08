<!-- Full file: source `docs/superpowers/specs/2026-11-09-process-diet-programme.md` in the private Umiesz repo, as of 2026-11-09. Hostnames, internal paths and logins redacted. -->

# Process diet programme (2026-11-09)

Status: active

## Why

Rename PR #4908 (four parent labels) touched 100 files; about 10 carried the change. The rest kept copies of
the same wording in step: code comments and docstrings that used the label as the concept's name (~40 files),
tests pinning the literal (~21), approved QA items the quote ratchet forced to follow (17), dated specs and docs
(8), agent memory. The audit behind this plan measured the same shape across the repo:

| Surface | Measured (2026-11-09) |
|---|---|
| QA items | 1432, all human-approved; 1818 APPROVED vs 2 NEEDS_WORK since Aug, 0 since Oct; 548 of 818 approvals since 10-09 were bulk clicks the gate did not need; 38% of main commits touch `backend/qa_items/`; ≥277 of 540 text-only edits hit items approved ≥14 days earlier; validator ≈168 Opus-hours/month |
| Copy in code | 861 of 1234 frontend source files hold Polish literals; ~13.5k comment lines quote UI copy; ~2,300 jest queries and ~1,100 pytest asserts pin Polish strings; `check_test_pins.py` skips <3-word strings and Python, and `pin-ok` costs three words |
| Rulings | 902 files, 640 written in October; 58% of Oct–Nov are one-screen picks; amendments only in prose; `search` is an unranked substring match; `scripts/decisions.py` was not executable |
| Docs | 162 commits edited 85 of 169 dated specs after merge; `docs/README.md` 81 KB; `docs/TODO_DEFERRED_LEDGER.md` 45% done/stale rows; `qa-reports/` 77 MB; ~29 MB audit JSON(L) under `docs/` |
| Instructions | root CLAUDE.md 30 KB + frontend 24 KB + backend 9.5 KB + e2e 10 KB; incident narrative and a shell list the hook already enforces |
| Agents | 92 of the last 300 merged PRs were `docs(patterns)` memory PRs; ~40–48% of issues are process-generated (90 `PLAYBOOK:` proposals/month, 55 QA-item rewrites, CI, bake, residual lists) |

The rulings of 2026-11-09 (`scripts/decisions.py search 2026-11-09`) set the target. Three principles: **one home
per fact**, **things retire**, **trust the automation already trusted**.

## Tracks

Each track is one PR unless noted. Opus leads design and every review; GLM implements specified code
(`.claude/skills/delegate-to-glm/`); walks are Opus. Only track K edits the CLAUDE.md files after PR 0; other
tracks put their wording in their own docs (`docs/STAGING.md`, `docs/TESTING.md`, skills) and hand CLAUDE.md
lines to K.

### PR 0 — rulings and rules (this PR)

The twelve 2026-11-09 rulings, the CLAUDE.md lines that apply from today (QA-item criteria, copy one home,
specs are records, ruling tiers, the artifact meta rule), executable bits on `scripts/decisions.py` and
`backend/content/drift_ledger.py`, this plan.

### Track Q — QA pipeline

Rulings: `2026-11-09-qa-agent-pass-is-approval`, `-qa-requires-human-advisory`, `-qa-items-retire`,
`-weekly-qa-digest`, `-agent-memory-batched` (validator half).

1. **Agent pass approves.** Recording a gate-eligible PASS (`backend/scripts/qa_agent_verdict.py`) runs the
   same verdict sync a human approval runs (`qa_verdict_sync_task`: closes `issue:`). The bulk
   `POST /approve-agent-passed` and its `/qa` button go; `/qa` shows such items as approved by the agent.
2. **Gate.** `deploy/qa_gate.py` stops treating `requires_human` as disqualifying; the confidence bar and
   FAILED/BLOCKED blocking stay.
3. **Asks.** The validator (`.claude/skills/validate-qa/`, `automation/qa-validator/PLAYBOOK*.md`) no longer
   raises a listen-to-audio ask; taste and device asks stay advisory.
4. **Retirement.** A script lists items approved at their current revision whose revision has been on prod for
   14 days and opens one PR deleting them (weekly). Inputs: verdict rows on staging, prod promotion history.
   Retired items need no gate, ratchet or `/qa` change beyond disappearing from the tree; verify each.
5. **Weekly digest** on the staging `/qa` page: since the last digest — advisory asks with their screenshots
   and an OK / rework action, defects the validator caught (`[QA]` issues with links), `status:needs-human`
   issues still open. One Telegram message a week links to it; per-cycle validator summaries go out only on
   FAILED, BLOCKED or an escalation.
6. **PLAYBOOK proposals** batch into one issue a day.
7. Docs: `docs/STAGING.md`, `automation/qa-validator/README.md`, the validate-qa skill; CLAUDE.md QA section
   wording handed to K.

Walk the digest as a QA reviewer at 360 px and desktop; one QA item for it.

### Track K — knowledge surface

Rulings: `2026-11-09-ruling-tiers`, `-dated-specs-are-records`, `-agent-memory-batched` (issue-agent half),
`-new-artifact-names-reader`.

1. `scripts/decisions.py`: `kind: policy|pick`, `subject:` for picks, `amends: [ids]`; `check` validates
   them; `list`/`search` show policy by default (`--all` for picks) and rank id/scope/ruling-line hits above
   body hits; a scope alias map (`math`/`matematyka` → `maths`, …).
2. Classify all rulings (kind, subject, `amends` from prose). Judgement work: Opus, medium effort, batches.
3. A check that a PR edits a merged dated spec or plan only on its `Status:` line, run on docs-only PRs too.
4. `docs/README.md` becomes an index: path + one English line, no UI copy, ≤20 KB.
5. CLAUDE.md diet: root ≤15 KB, frontend ≤10 KB, backend and e2e trimmed. Incident narrative moves to
   `docs/CI_AND_RELEASE.md` / `docs/TESTING.md`; Children's UX detail to `docs/UX_GRADES_1_8_DESIGN.md` with
   one-line pointers; the shell list `bash_guard.py` already enforces becomes one line; model delegation is
   said once. The PR body maps every removed rule to its new home; the reviewer checks none is lost.
6. Issue agent: PATTERNS memory flushed in at most one PR a day (`.claude/skills/process-issues/` §9).
7. PostToolUse `pr_land.py` hook: a shell prefilter so Python starts only when the command can matter.

### Track D — dead weight (own PR)

Ruling `2026-11-09-dead-weight-out-of-tree`. Remove from the tree: `qa-reports/` of shipped deliveries,
unreferenced audit data under `docs/`, done/stale ledger rows. Before each removal, grep docs, tests, scripts
and skills for readers; anything read stays. `docs/licensed/` stays.

### Track C — copy one home (several PRs)

Rulings: `2026-11-09-copy-one-home`, `-public-pages-i18n-ready`.

- **C0 guard.** `scripts/check_test_pins.py`: a copy `pin-ok` must cite an existing ruling id; the word floor
  drops to 2; a test literal equal to a string a `*Copy.ts` module exports is flagged (import it).
  `docs/TESTING.md` follows.
- **C1 public catalog.** A keyed per-locale catalog for the logged-out pages (landing, `/funkcje`, `/o-nas`,
  `/faq`, public chrome), Polish only; decide whether the server-rendered chrome (`backend/app/templates/`)
  reads the same catalog. No locale routing. Walk it.
- **C2 sweeps**, one short PR per area so they land before they conflict: move every string a test pins into
  the area's copy module and import it in the test; rename comments and docstrings that use a label as the
  concept's name; backend user-facing strings (titles, API errors) into module constants. Areas in order:
  worksheet + exercise sets + family pages; child home and shell; exercise chrome (not content); lessons;
  teacher; auth and registration; backend services; admin last. No behaviour change, so no QA items.

## Order

PR 0 lands first. Q, K, D and C0 run in parallel worktrees (disjoint files; K alone owns CLAUDE.md). C1 after
C0; the C2 waves after C1, one at a time.

## Done when

- A rename like #4908 touches the copy module, the code that renders it, its guard test and at most a pending
  QA item: ≤15 files.
- No human click is needed for a passing QA item; the owner's QA contact is the weekly digest and failures.
- `backend/qa_items/` holds only live items; quote-sync edits to approved items stop.
- `scripts/decisions.py list` prints policy only; picks carry a subject.
- Root CLAUDE.md ≤15 KB, frontend ≤10 KB; dated specs untouched after merge except `Status:`.
- At most one patterns PR a day; one PLAYBOOK issue a day.
