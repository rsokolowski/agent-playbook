# Examples

Twelve examples (24 files) from the private Umiesz repo, taken from `origin/main` at `8bc60efa4e` (2026-12-08). Most are excerpts. The first line of every file names its source path and commit and says what was cut. Nothing is rewritten: internal hostnames, paths and logins other than mine are replaced with `<placeholders>`. Paths, issue and PR numbers inside the files point into the private repo.

**Start here, 10 minutes: [01](01-pr_land.excerpt.py), [02](02-bash_guard.excerpt.py), [03](03-external-coding-models-evaluation.excerpt.md).**

| # | Files | What it shows |
|---|---|---|
| 01 | [01-pr_land.excerpt.py](01-pr_land.excerpt.py) | **Agents don't stop at "PR opened".** A Stop hook blocks the end of a turn while a PR the session opened is open and unwatched. After three blocks it lets the turn end and tells me. A background watcher wakes the session on red, conflict or merge, with the next step printed. |
| 02 | [02-bash_guard.excerpt.py](02-bash_guard.excerpt.py) | **Shell rules that used to be prose, enforced as a PreToolUse hook.** A blocked command comes back with what to do instead. It guards against accidents, not attacks: it fails open on its own bugs, and Bash stays available. The boundary for untrusted input is the sandbox in 05 and the tool rails in 06. |
| 03 | [03-external-coding-models-evaluation.excerpt.md](03-external-coding-models-evaluation.excerpt.md) | **Model routing from measurement.** Seven real repo tasks replayed against their hidden tests, blind judges and a reviewer-recall test, with the harness held constant (GLM run inside Claude Code). Re-run when GLM-5.4 shipped, and the routing changed. H.1 traces a fake "overloaded" 529 through a logging proxy to one block of Claude Code's system prompt. |
| 04 | [04-issue-agent-run_once.excerpt.sh](04-issue-agent-run_once.excerpt.sh), [04-unattended_turns.sh](04-unattended_turns.sh), [04-unattended_turns.md](04-unattended_turns.md) | **The unattended runtime.** A cron-driven `claude -p` cycle: one cycle at a time, a daily run cap, web tools turned off at the harness because issue text is untrusted, secrets scrubbed from the model's environment, and a quota wall told apart from a failure. `unattended_turns.md` is the system-prompt text that stops an unattended run from ending on a progress report. |
| 05 | [05-content-agent-sandbox.excerpt.md](05-content-agent-sandbox.excerpt.md), [05-session_exec.excerpt.sh](05-session_exec.excerpt.sh) | **A web-browsing agent in a two-user container.** The session user never sees a secret and cannot post anything. Between sessions every process of that user is killed, and every file a session could use to steer the next one (`CLAUDE.md`, hooks, skills, MCP config) is deleted. The residual risk is written down. I approve every draft before anything is public. |
| 06 | [06-gh.excerpt.sh](06-gh.excerpt.sh) | **The tool enforces what the prompt asks.** The issue agent's only authenticated path to GitHub. The prompt says to wait for green CI; `pr-merge` re-checks every precondition itself (its own branch, not a fork, checks green, mergeable). An issue from an untrusted author is escalated, never implemented. |
| 07 | [07-memory-BUDGETS](07-memory-BUDGETS), [07-trap_gate.py](07-trap_gate.py) | **Agent memory with size limits.** Over the soft budget, the next cycle compacts memory instead of working the queue; over the hard one, CI fails. The numbers come from measured growth and floors. A new lesson over 400 characters is refused when it is written. |
| 08 | [08-decisions.excerpt.py](08-decisions.excerpt.py), [08-rulings/](08-rulings/), [08-present-decision-SKILL.excerpt.md](08-present-decision-SKILL.excerpt.md) | **My decisions as agent memory.** 1,444 ruling files; 54% are one-screen picks (a label, a layout, one of four drawings) and the rest are policies. They are schema-checked in CI and searched before any choice. `present-decision` is how an agent asks me: one static page, one link, a pasted-back answer, with plain-language fields linted. Five real rulings, each of which moved a task or set a boundary. |
| 09 | [09-generate-assets-SKILL.excerpt.md](09-generate-assets-SKILL.excerpt.md) | **A skill that learns from my rejections.** How an agent inspects a generated picture, rewritten after I failed 7 of 14 scenes the agents had passed, and the first 10 entries of a lessons log that grows with every picture I reject. |
| 10 | [10-llm_fallback.excerpt.py](10-llm_fallback.excerpt.py), [10-llm_budget.excerpt.py](10-llm_budget.excerpt.py), [10-prod_autopromote.excerpt.sh](10-prod_autopromote.excerpt.sh) | **Failure handling in production.** LLM provider fallback with a circuit breaker; daily LLM call caps per family and platform-wide, so one household cannot pool its children's limits into an outage; a production promoter that fails closed ("an unreadable table is unknown, not approved"). |
| 11 | [11-CLAUDE.md](11-CLAUDE.md) | **The 101-line contract every session loads.** Read the ownership paragraph at the top, "Landing a PR" and "Model delegation". Most of the rest is pointers, because rules that could be checks became checks. |
| 12 | [12-process-diet-programme.md](12-process-diet-programme.md) | **I measured the overhead my own process created, and cut it.** The plan of 2026-11-09. What it changed is measured below, including what it did not fix. |

## What the process diet changed (measured 2026-12-08)

Thirty days before the plan (2026-10-10 to 11-08) against thirty days after (11-09 to 12-08), from `origin/main` and the GitHub issue list.

| | Before | After | The plan's target |
|---|---|---|---|
| Merged PRs that change only agent-memory files | 461 of 1,228 (37.5%) | 77 of 759 (10.1%) | At most one patterns PR a day: 15 in the last 15 days, met |
| Issues opened by the process itself | 424 of 608 (70%) | 234 of 395 (59%); 50% in the last 15 days | None set |
| of which validator playbook proposals | 90 | 23 | One proposal issue a day: 11 in the last 15 days, met |
| of which QA-item tracking issues | 84 | 23 | No human click for a passing item |
| of which follow-up checklists | 156 | 80 | |
| of which CI and flaky-test issues | 94 | 108 | Rose |
| Root `CLAUDE.md` | 30.7 KB | 17.8 KB | ≤15 KB: missed |
| `frontend/CLAUDE.md` | 23.8 KB | 9.7 KB | ≤10 KB: met |
| `docs/README.md` (the docs index) | 81 KB | 25 KB | ≤20 KB: missed |
| Main commits touching QA-item files | 38.8% | 31.9% | Quote-sync edits stop: partly |
| New rulings | 690 (23 a day) | 547 (18 a day, 28 of them the plan's own) | None set |

How it was counted:

- **Memory-only PRs.** Each merged PR is one squash commit on `main`. A PR counts when every file it changes is an agent-memory file (`PATTERNS*.md` or the validator's `PLAYBOOK*.md`).
- **Process issues.** An issue counts when its title starts with `PLAYBOOK`, `[QA]`, `CI:`, `Flaky:` or `Flake:`, or it carries `type:ci`, `type:qa` or `type:followup`. Everything else (user feedback, bugs, UX, content, features, findings of the usage and session reviews) counts as product work. The 2026-11-09 audit used a narrower definition and found 40–48%, so compare the two columns here, not with that figure.
- **Sizes** are bytes on `main` at the last commit before 2026-11-09 and at `8bc60efa4e`.

What it did not fix: merged PRs fell by 38%, mostly because memory PRs dropped; other PRs went from 767 to 682. Twelve of the memory PRs in the last 15 days were compactions. CI issues rose, and the root `CLAUDE.md` is still 2.8 KB over its target.
