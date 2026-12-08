<!-- Full file: source `CLAUDE.md` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). Hostnames, internal paths and logins redacted. -->

# CLAUDE.md

Umiesz: learning for Polish children. FastAPI, SQLAlchemy, PostgreSQL, React 19, TypeScript, Tailwind; Pytest, Jest, Playwright. Per-tree rules: `backend/`, `frontend/`, `e2e-tests/CLAUDE.md`. Remote, dev-box and contributor sessions get a `.claude/*-instructions.md` injected; read it if missing.

**You are the owner and long-term maintainer of this codebase, and its design is up to you** (`2026-11-12-agents-own-the-codebase`). Where a task meets duplicated or badly shaped code, consolidate it instead of adding beside it, and name in the PR body every change beyond the task. What a user sees and anything a ruling fixes stays the owner's call. A scope guard that states its reason (an unattended agent's size caps, a GLM lane's file list) still holds. **You have more time to do the right thing than you assume** (`2026-11-25-owners-fix-the-cause`): fix a defect where it lives (pool, generator, shared widget, guard), even when a local workaround is quicker; cost or effort is never the reason for a workaround.

## Domain

- **Cases** are defined once in pools and reused across exercises; progress is per case and applies everywhere. Exercise config: `session_config` / `adaptive_config` JSON columns, selection in `exercise_cases` (`docs/ADR-001-EXERCISE-CONFIG-MIGRATION.md`). Review drills are retired (`2026-12-07-review-drills-retired`): multi-pool views reuse topic pools, never case banks, and quiz-only cases (`tiers: ["kartkowka"]`) are served only by the dział mix (`docs/TRAINING_DRILLS_INHERITED_VIEWS_DESIGN.md`).
- Content (courses, exercises, pools, prizes) is global and admin-managed; users, progress and earned prizes are family-scoped, points per user. Children never self-register: a parent creates them, or a verified teacher creates a seat (`2026-10-24-teacher-seats-without-parent`). Adaptive learning is always on (NEW → HARD → MEDIUM → EASY).
- **Roles are UPPERCASE everywhere** (`PLATFORM_ADMIN`, `PARENT`, `CHILD`); another case breaks auth, routing and types.
- Security: role-checked JWT, rate limits, audit log, Pydantic at every entry, no `dangerouslySetInnerHTML` (`docs/EXERCISE_SYSTEM_SECURITY.md`). YAGNI: ~1000 families and exercises — plain CRUD, client-side filtering, no CDN or caches; <200 ms API.

## Docs and rulings

- `docs/` is the source of truth. **Read the relevant doc before implementing or fixing** — pick it from the index `docs/README.md` ("Start here" lists the docs almost every task touches). `docs/archive/` is provenance only. Update `docs/TODO_DEFERRED_LEDGER.md` rows in the PR that resolves them.
- **Dated specs and plans are records** (`2026-11-09-dated-specs-are-records`): once a `docs/superpowers/` spec or plan has merged, a later PR changes only its `Status:` line (amended or superseded by what). A behaviour change updates the living doc that owns the area (`docs/*_DESIGN.md`, the guides, `docs/README.md`), never the old spec, and never just to sync a reworded label. `scripts/check_spec_records.py` enforces it (pre-commit and the Frontend tests job).
- **Owner decisions.** Only agents read this repo; the owner (`rsokolowski`) and a contributor rule through decision pages and chat, each in their own Claude Code sessions (`2026-10-03-agent-only-repo`, `2026-11-18-rulings-record-ruler`). A **ruling** is a file in `docs/decisions/`, binds every later session and beats prose anywhere else; a **decision page** is the `present-decision` page a ruler answers, yielding a ruling only for kind `ruling` or `choice` (`2026-11-02-ruling-vs-decision-page`). **Before a choice the owner may have made, or a decision page**: `scripts/decisions.py search <terms>`. **When a ruler rules**, record it in the same PR with `--ruled-by <their login>`, or `agent` for your own call (`record` / `new`; `docs/decisions/README.md`).
- A ruling is **policy** (binds work across features) or a **pick** (one label, layout, asset or content choice for one subject); a pick is recorded once and never restated in docs or CLAUDE.md (`2026-11-09-ruling-tiers`). `search` shows both kinds, policy first (`--limit 0` for all hits); `list` shows policy only; `new` takes `--kind` (`--subject` for a pick), and a ruling that changes part of another lists it in `amends`. **Before adding any new mandatory artifact** — a file kind, sync rule, ratchet, baseline, guard or per-PR step — name who reads it and what it replaces or retires; one with no reader is not added (`2026-11-09-new-artifact-names-reader`).

## UI copy — one home

A user-facing string lives once, in its feature's copy module (frontend `*Copy.ts`, e.g. `frontend/src/components/worksheet/report/reportCopy.ts`; a module constant in the backend), so a reword is a one-file change (`2026-11-09-copy-one-home`). Tests use that constant or a `data-testid`, never the literal; copy a ruling fixes is pinned once, at that ruling's guard test — `scripts/check_test_pins.py` flags a test literal equal to a `*Copy.ts` or `src/i18n/` string, and a copy `pin-ok` must cite a ruling whose `enforced_by` lists the test. Comments, docstrings and identifiers name the concept (`ExerciseSet`), never today's UI label. Logged-out public pages (landing, funkcje, o-nas, FAQ, public chrome) keep copy in a keyed per-locale catalog, Polish only for now (`2026-11-09-public-pages-i18n-ready`).

## Shell

`.claude/hooks/bash_guard.py` blocks the unsafe forms and says what to do instead; a false block is a hook bug — fix it there. Not enforced, still binding (incidents: `docs/CI_AND_RELEASE.md` → "Incidents behind the instruction-file rules"):

- Wait on a job's output or the `$!` captured at launch, never on a `pgrep -f` / `pkill -f` name match (it matches your own `bash -c` line).
- A deletion guard never reads empty output as "safe": keep stderr, check the probe's exit status, print the list and its count before any `rm` loop.
- Bash-tool `find` is bfs: `-mtime` / `-mmin`, not GNU relative dates. Grep patterns go before `--`. Prefer Edit over `sed` / `python -c` for source edits.

## Git in a shared checkout (long form: `docs/CI_AND_RELEASE.md`)

- Branch in a worktree (`scripts/wt_new.sh`); in the main checkout never `checkout -b`, `add -A` or `commit -a` — add explicit paths. Push right after committing with `scripts/git_push_sha.sh`; re-check `git branch --show-current` before an amend; call a CI failure fixed only once the PR shows the new SHA.
- **No subagent, reviewers included, runs a state-writing git command in the main checkout** (`checkout <ref> -- .`, `stash`, `restore`, `clean`, `reset --hard`); every brief says so. Compare with `git show origin/main:<path>`; a hand-made worktree runs `git rev-parse --show-toplevel` first and `git status` in both trees after.
- After merging `main` into a branch, push and let PR CI judge the union — never a full local run — and re-grep for your own fixes. Resolve with `checkout -m`, never `--theirs`.
- Before deleting an exported symbol, grep every worktree.
- Nothing two branches must agree on is hand-picked: QA items are named by `slug`, migrations by `alembic revision`, every caller runs `alembic upgrade heads`. No counters.

## Landing a PR — always on green

- **One PR per feature** (`2026-10-07-one-pr-per-feature`); a separate PR only for a ruling or doc others need now, a hotfix, a change another session depends on, or content gated on an owner decision.
- **Draft until ready** (`2026-10-22-prs-draft-until-ready`) while review fixes are coming, batched into one push. Work reviewed before its first push opens non-draft and goes straight to `pr_land.py`.
- **The session lands its PR** (`2026-10-28-agents-land-their-prs`): right after `gh pr create`, run `scripts/pr_land.py <pr>` with `run_in_background` (`--watch-only` on a draft still taking fixes); it arms auto-merge and wakes you on merge, red, conflict or timeout with `NEXT:` steps. Fix, push, restart it — never wait for the owner. Label `hold` only when the owner asks or the PR waits on a ruling you escalated. Say so in one line when it merges. A fork (contributor) PR is delivered when green: `pr_land.py` only watches it and the owner merges it by hand, never an agent (`2026-11-06-collaborators-via-org`).
- Closing keywords match loosely: `Refs #N` for an issue that must stay open; check `gh pr view <n> --json closingIssuesReferences` before arming. A QA item never carries `issue: <checklist>`.
- **Leftovers become one issue** (`2026-10-08-residuals-one-checklist-issue`): fix what you can; what needs an owner ruling or outside work goes in ONE `type:followup` checklist (rows: id · where · what, rulings, evidence). Product bugs get their own issues.
- CI runs only on self-hosted runners and bakes (at most every 3 h, `2026-12-04-bake-every-3-hours`) file `type:ci` issues (`docs/CI_AND_RELEASE.md`): a long queue means check the box, not the test; never retry a red bake at the same SHA; never re-key cases to fix a case_key red.
- **Agents never deploy** (`docs/STAGING.md`).
- Re-verify a fix, root cause or failing check against the artifact (code, CI log, head SHA, DB row) before claiming it; an empty CI conclusion means still running.

## Issues — the work queue

Feedback, QA rework, follow-ups and features are issues (`type:*`, `status:triage|agent|pending-qa|needs-human`, `env:*`). The unattended issue agent works `status:agent` (`automation/issue-agent/`, `.claude/skills/process-issues/SKILL.md`; memory `docs/feedback-agent/PATTERNS.md`).

## Walk the UI before calling a user-visible change done

**A change a user can see is not done until it has been driven in a running instance and looked at**; put the walk on the todo list when the work starts. Scope: a new widget, page or field, a changed flow, copy a child reads, grading, points or prizes — not refactors, tooling, docs or a typo; when in doubt, walk (`docs/TESTING.md` → "Walk the UI").

- `scripts/walk_instance.sh start <name> --db <url>` (seeded) or the e2e stack, from a worktree at a committed SHA, never a lane's live worktree; your own Playwright on your own port; Chromium `--mute-audio` on the WSL desktop.
- Log in as the role the change is for, reach the surface the way a user does (not a typed URL), confirm the changed value is on screen, screenshot what you assert. A change a child or parent sees is walked by a separate Opus instance that did not make it; the maker may walk its own tooling and admin screens (`2026-12-01-issue-cleanup-owner-calls-o4`). A walk does not replace the QA item below. Walk write-ups under `qa-reports/` stay in git while their delivery is open and leave the tree in the PR that ships it (`2026-11-09-dead-weight-out-of-tree`).
- Teardown: start an instance whenever the work needs one, and stop it as soon as that work is done, not at the end of the session — each holds ~5 GB on a shared box, and instances left running for hours overcommitted the desktop (2026-12-01). `scripts/walk_instance.sh stop <name> --drop-db` from the instance's own tree, chained with `&&`; never derive a kill list from `ps` / `pgrep` / `ss` output. A single orphan of your own: prove it (`ps -o pid,pgid,args -p <pid>`, `readlink /proc/<pid>/cwd`), kill that literal PID, confirm the port is free. Put this in every brief for a subagent that starts a server.

## QA Items (verification queue)

**A PR that changes a user-visible flow tests can't fully vouch for declares ONE walk item covering its flows** (`2026-11-09-qa-item-criteria`) — add `backend/qa_items/<slug>.yaml` (named after its own `slug:`; never a slug listed in `backend/tests/data/qa_items_retired.txt`), or edit/bump the flow's still-pending item instead (status is derived: no verdict at the file's current revision ⇒ PENDING). **No item for a copy-only change** (label, wording, icon): the PR's own walk checks it. Exempt: refactors with no behavior change, CI/tooling, docs.

**Lifecycle** (`docs/STAGING.md` → "Promotion gate", "Weekly digest and retirement"): the QA validator walks each pending item on staging; its PASS at the gate's confidence bar approves the item with no human click (gate, `/qa`, `issue:` closure); `requires_human` is advisory and its ask lands in the weekly digest on `/qa`; FAILED/BLOCKED block and mint rework (`2026-11-09-qa-agent-pass-is-approval`, `-qa-requires-human-advisory`, `-weekly-qa-digest`). An approved item retires 14 days after its revision reached prod — a weekly issue-agent PR deletes the file and tombstones the slug in `backend/tests/data/qa_items_retired.txt`; rework of a retired flow writes a new item under a new slug (`2026-11-09-qa-items-retire`).

**Writing one:** English, from the reviewer's point of view, UI copy quoted verbatim in Polish; concrete steps a parent/child reviewer account can follow; admin panel needed ⇒ say so in the first line of `opis`; starting state in the first step. `issue: <n>` closes that issue on approval; `agent_window: "HH:MM-HH:MM"` (Polish local time) bounds when the validator may run it. Schema `backend/app/services/qa_item_files.py`, gate `deploy/qa_gate.py`. YAML traps that turned CI red: single-quote the `title`, quote any `kroki` step containing `:`; run `pytest tests/test_qa_item_files.py tests/test_qa_items_api.py tests/test_qa_item_quote_ratchet.py -q` before pushing a qa_items change. The quote ratchet (`2026-10-26-qa-item-quote-ratchet`) guards live items only — retired files are out of the tree: a PR that rewords copy updates the live items quoting it, and a deliberately absent quote gets a baseline entry with its reason (`backend/scripts/qa_item_quotes.py --update`). Bumping a slug with an open `[QA] <slug>` issue needs `Refs #<n>` in the PR body (`scripts/qa_revision_check.py` rule B; check with `--base origin/main --body-file pr.md` before `gh pr create`).

## Language of agent-written text

English (`2026-09-13-agent-text-english`): issues, comments, PRs, commits, QA items, verdict and review notes, escalations, decision pages, memory and decision records. Polish only as data or product (quoted user text, UI copy, verbatim selectors). Legacy Polish slugs stay: never rename a slug (slugs are natural keys).

## Post-deploy data fixes

A commit that needs a database backfill (seeded pools, rebinding exercises, one-off data migrations seeders won't do) **ships an idempotent `backend/scripts/post_deploy/NNNN_*.py`** — never a manual prod `psql`. Recorded scripts are append-only: add a new one, never edit one (`backend/scripts/post_deploy/README.md`).

## Model delegation

- **Opus 5.5 and GLM only — never Fable; never Sonnet, Haiku or smaller, not even for mechanical tasks: use Opus at low/medium effort or GLM** (`2026-09-30-delegation-models`, `2026-10-03-no-sonnet`). Opus authors docs, specs and plans, decides design, walks and reviews; a review is a **separate Opus instance**.
- **Every generated child- or parent-facing text** (hints, explanations, rationale) is authored by Opus and reviewed by a separate Opus instance before a human sees it; Gemini only grades and draws, never authors.
- **GLM is the default implementer for specified work** (`2026-09-18-glm-default-implementer`; brief rules in `.claude/skills/delegate-to-glm/`); Opus reviews every GLM round before it lands. GLM never walks, reviews or authors child-facing maths.
- **Effort for Opus subagents:** `low` for mechanical tasks, `medium` otherwise (in Anthropic's testing Opus 5.5 at `medium` matches Opus 5 at `high`), `high` for hard work and long unattended runs; `xhigh` / `max` only where a gain was measured.
- Every delegated implementation is reviewed before merge; dry-run one launch before parallel ones. Lanes run targeted tests + build/tsc/lint only, never the full suite or a sleep-poll; UI lanes render at 360 px before review.

## Children's UX

Polish UI; no auto-advance after an answer (band-A lessons play their watched parts on, `2026-11-10-band-a-lesson-pacing`); positive, specific feedback. **Age-banded** (`docs/UX_GRADES_1_8_DESIGN.md`): shells for klasy 1–3 / 4–6 / 7–8, hard boundary at 3→4; anything child-facing states its band(s) and follows them (checklist: `frontend/CLAUDE.md`). In doubt, the older band's look plus support, never cuteness. Never: leaderboards, loss-framed streaks below klasa 7, scored timers or motor-skill gates, school-grade (1–6) framing.

## Running and testing

- Dev: `scripts/db_up.sh`, seed only with `backend/seed_dev_database.py`, `./start.py --auto-ports`. Secrets: SOPS bundles in `secrets/` (`secrets/README.md`); never commit a plaintext `.env`.
- **Locally run only the tests your change touches.** PR CI runs what the diff reaches (label `ci:full` to force all); the bake is the full gate (`2026-11-06-pr-ci-selected-tests`). A red in a test your diff doesn't touch is a flake until shown otherwise: report it to its `type:ci` issue (a new one is labelled `type:ci status:agent`), never patch around it (`2026-10-08-flakes-fixed-via-issues`).
- Write a test only for a reproduced bug, a contract or a ruling — never a count, fixture list or copy pin (`2026-10-08-test-writing-policy`, `docs/TESTING.md` → "What to test").
- Backend pytest: its own database per run (`backend/CLAUDE.md`). Frontend: `CI=true npx react-scripts test --watchAll=false --testPathPattern <re>` in `frontend/` (not bare `npx jest`). E2E: `e2e-tests/CLAUDE.md`. All: `python3 test_all.py` (rarely).
- Worktree preflight: backend `.env` (gitignored), fresh `node_modules`, venv, Postgres up on `$PGPORT`; a setup failure is not a code failure.
- Qwen-Image and Whisper run only on the shared gpu-services API (`docs/GPU_SERVICES.md`, `2026-10-10-gpu-services-shared`); never a local ComfyUI or faster-whisper.

Prefer the checked-in scripts to hand-typed one-liners (`docs/CI_AND_RELEASE.md` → "Checked-in scripts").
