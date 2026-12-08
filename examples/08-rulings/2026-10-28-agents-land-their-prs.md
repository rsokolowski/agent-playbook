---
id: 2026-10-28-agents-land-their-prs
date: 2026-10-28
status: active
kind: policy
scope: [git, process]
source: chat
supersedes: [2026-10-03-agents-push-and-merge]
enforced_by: [scripts/pr_land.py, .claude/settings.json, .claude/hooks/bash_guard.py]
ruling: Agents push, open PRs and comment on issues unasked, and land their own PRs: delivered = merged, via scripts/pr_land.py in the background, reds and conflicts fixed on judgement. Merge waits only when the owner asks (label `hold`). Never force-push main, --no-verify or deploy.
---

The session that opened the PR keeps driving it to MERGED without waiting for the owner's green light. `hold` also covers a PR waiting on an owner ruling the agent escalated.

Owner, 2026-10-28: "My typical workflow is that once the work is ready I want the PR to merge. The typical issue I have is that the agent will send the PR and it will fail on CI and agent will not pick it up proactivelly (will not notice) or the PR will fail on merge conflict (and again will not notice)." Later the same day: "The agent should not wait for me green light for merge unless I've explicitly asked the agent to hold on with merging." And on the marker: "draft is fine but if hold is better then it is fine."

Evidence behind it: in the three weeks before, seven PRs needed the owner to notice (#3482, #4207, #3175, #3501, #2805 red; #4222, #4062 conflicting). Each time the agent armed auto-merge and ended its turn, or its background watcher died with the context. The owner leaves sessions running and closes them once a session reports the merge, so the session that built the PR is where the fix happens.

`hold` and draft stay distinct. Draft means the agent is still taking review fixes (`2026-10-22-prs-draft-until-ready`; `pr_land.py --watch-only` watches it). `hold` means the PR waits for the owner. Enforcement: the Stop hook blocks ending a turn while a PR this session touched is open, not held, and unwatched. The UserPromptSubmit hook reports a merge, red or conflict the session has not yet seen. bash_guard blocks a raw `gh pr merge --auto`. Design: `docs/superpowers/specs/2026-10-28-pr-land-autopilot-design.md`.

Carried over unchanged from `2026-10-03-agents-push-and-merge` ("Agents are free to push and merge"): CI's required checks are the gate, not the owner. Still binding: no production deploys (`2026-07-26-agents-never-deploy`), no workflow pushes from the dev box, and the one `--no-verify` exception is the isolated-test-DB workaround in `backend/CLAUDE.md`. What changed: `gh pr merge --auto --squash` and end-of-turn is no longer landing; `bash_guard.py` blocks the raw command.
