#!/usr/bin/env bash
# EXCERPT: source `automation/issue-agent/gh.sh` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). 1,769 lines. Kept: the header (usage and the merge rails), the trusted-author list and the guarded pr-merge. Cut: everything else (marked). Hostnames, internal paths and logins redacted.
#
# gh.sh — the GitHub side of the loop. Plain REST with the agent's own PAT
# (agent.env), never the `gh` CLI. Where a box has a `gh` login at all it is a
# deliberately read-only PAT (docs/STAGING.md §2, the staging box's autodeploy)
# that must never gain the write scopes this script needs; the issue-agent
# guest has none, so CI logs and artifacts are read through here too.
#
# Two halves. The issue half is the work queue itself: GitHub issues replaced
# the feedback table and the qa_items claim machinery, so reading the queue,
# commenting and moving labels IS the agent's bookkeeping. The PR half is
# unchanged from the feedback agent, including the merge rails: the agent is
# *told* to wait for green CI, but `pr-merge` re-verifies it independently — a
# PR is merged only if it targets main, comes from an issue/* branch of this
# same repository (a fork is refused even when its branch carries the issue/*
# name), is open and mergeable, and every CI run on its head commit has
# concluded successfully (check runs when the token can read them, workflow
# runs otherwise — see checks_for_sha). A confused or over-eager agent
# therefore cannot merge red or unrelated work.
#
# Usage:
#   gh.sh queue [--explain]                             # "<number>\t<title>\t<labels>\t<why>"
#                                                       #   why: status:agent|status:triage|reply:<login>@<time>[,closed]
#                                                       #   |untrusted-author:<login> (escalate, never implement)
#   gh.sh label-unlabelled-ci                           # +status:agent on a trusted type:ci issue that never had a status
#   gh.sh whoami                                        # login the token acts as
#   gh.sh search <term> [limit]                         # recurrence lookup, incl. closed
#   gh.sh open-issues-json <out-file>                   # every open issue as [{"number","title"}] JSON
#   gh.sh get <number>                                  # issue + comments as JSON
#   gh.sh issue-body <number> <out-file>                # the issue body, byte for byte, into a file
#   gh.sh comment <number>                              # body on stdin
#   gh.sh set-status <number> <status:label>            # swaps the status:* label
#   gh.sh close <number> [completed|not_planned] [--force "<reason>"]
#                                                       # completed on type:qa with an
#                                                       # unticked Findings key: exit 5,
#                                                       # --force comments the reason first
#   gh.sh reopen <number>
#   gh.sh add-label <number> <label>
#   gh.sh remove-label <number> <label>
#   gh.sh pr-create <head-branch> <title> <body-file>   # prints: <number> <url>
#   gh.sh pr-get <number>                               # PR JSON
#   gh.sh pr-checks <number>                            # pending|success|failure|none
#   gh.sh pr-wait <number> [timeout-seconds]            # 0 green / 1 red / 2 timeout / 3 API failure / 4 CI scheduled nothing
#   gh.sh pr-merge <number>                             # squash merge (guarded)
#   gh.sh pr-list-head <branch-prefix>                  # open PRs: "<number> <branch>"
#   gh.sh pr-close <number> <reason>                    # comment + close (guarded)
#   gh.sh fix-status --issue <n> [--build <sha>]        # merged PRs referencing <n>:
#                                                       #   "<pr>\t<sha>\t<merged_at>\t<in-build>\t<kind>\t<files>"
#                                                       #   + summary: NONE|AWAITING_DEPLOY <sha>|DEPLOYED <sha>|UNKNOWN
#   gh.sh tick-findings --issue <n> (--all | --key <k> [--key <k> ...])
#                                                       # flip Findings checkboxes to [x]
#   gh.sh pr-runs <number>                              # runs on the PR head: "<run-id>\t<status>\t<conclusion>\t<workflow>"
#   gh.sh run-jobs <run-id>                             # "<job-id>\t<status>\t<conclusion>\t<job>\t<failed steps>"
#   gh.sh run-log <job-id> <out-file>                   # one job's full log into a file (works mid-run)
#   gh.sh run-artifact <run-id> <name> <out-dir>        # download + unpack (e.g. e2e-artifacts); prints the files
#
# The CI reads above exist because the model's own `gh` CLI has no login on
# the agent's box; gh.sh is the agent's only authenticated path to GitHub.
set -euo pipefail

# [... lines 60-265 cut: transport, caching, queue ordering, the token login lookup ...]

# The only logins whose status:agent / status:triage issues are offered as
# work: the operator, the agent itself (previous cycles, the backends'
# feedback/QA mirror, the exercise-request sweeper) and GitHub Actions (red
# bake / flaky-test issues). An issue template applies `status:agent` for any
# author, a Read-role contributor included, so a labelled issue by anyone else
# is listed with `untrusted-author:<login>` for the agent to escalate, never to
# implement (collaborator onboarding design 2026-11-06, section 4.1). Not read
# from the environment on purpose: nothing the agent runs can widen it.
readonly ISSUE_AGENT_TRUSTED_AUTHORS="rsokolowski <agent-login> github-actions[bot]"
# The one login whose reply on an untrusted-author issue hands it over as work.
readonly ISSUE_AGENT_OPERATOR="rsokolowski"

# [... lines 277-1439 cut: the queue and the other subcommands ...]


# Guarded squash merge. Every precondition is re-checked here rather than
# trusted from the caller.
cmd_pr_merge() {
    is_uint "${1:-}" || die "usage: gh.sh pr-merge <number>"
    local number="$1" pr state base head head_repo base_repo mergeable draft checks payload out

    pr="$(cmd_pr_get "${number}")" || die "could not read PR #${number}"
    { read -r state; read -r base; read -r head; read -r draft; read -r head_repo; read -r base_repo; } \
        < <(json_get state base.ref head.ref draft head.repo.full_name base.repo.full_name <<<"${pr}")

    [[ "${state}" == "open" ]]                 || die "PR #${number} is '${state}', not open"
    [[ "${draft}" != "true" ]]                 || die "PR #${number} is a draft"
    [[ "${base}" == "${GITHUB_BASE_BRANCH}" ]] || die "PR #${number} targets '${base}', not ${GITHUB_BASE_BRANCH}"
    # Only the agent's own branches are auto-mergeable. Human PRs are never
    # touched by this loop even if their number is passed in by mistake.
    [[ "${head}" == issue/* ]]                 || die "PR #${number} head '${head}' is not an issue/* branch — refusing to merge"
    # A rescue PR holds memory notes that conflicted with main: they are folded
    # into the batch copies by meaning (SKILL §1b), never merged as they stand.
    [[ "${head}" != issue/patterns-rescue-* ]] || die "PR #${number} is a memory rescue PR — fold its rows into the batch copies and close it, never merge it"
    # A fork branch can carry the issue/* name; the head repository decides.
    # A null head.repo (deleted fork) reads as "" and is refused by the same
    # comparison (collaborator onboarding design 2026-11-06, section 4.1: the
    # issue agent never acts on a PR whose head repo is a fork).
    [[ "${head_repo}" == "${base_repo}" ]]     || die "PR #${number} is cross-repository (${head_repo}) — refusing to merge"

    checks="$(cmd_pr_checks "${number}")" || die "could not evaluate checks for PR #${number}"
    [[ "${checks}" == "success" ]] || die "PR #${number} checks are '${checks}' — refusing to merge"

    # GitHub computes `mergeable` asynchronously; null means "ask again".
    local tries=0
    while true; do
        mergeable="$(json_get mergeable <<<"${pr}")"
        [[ -n "${mergeable}" ]] && break
        (( ++tries >= 6 )) && die "PR #${number}: GitHub never reported mergeability"
        sleep 5
        pr="$(cmd_pr_get "${number}")" || die "could not re-read PR #${number}"
    done
    [[ "${mergeable}" == "true" ]] || die "PR #${number} is not mergeable (conflicts?) — needs a human"

    payload="$(mktemp)"
    NUMBER="${number}" python3 -c '
import json, os
print(json.dumps({"merge_method": "squash",
                  "commit_title": "Merge issue fix PR #%s" % os.environ["NUMBER"]}))
' > "${payload}"

    if ! out="$(gh_api PUT "/repos/${GITHUB_REPO}/pulls/${number}/merge" "${payload}")"; then
        rm -f "${payload}"
        die "merge of PR #${number} was rejected by GitHub"
    fi
    rm -f "${payload}"
    log "merged PR #${number} into ${GITHUB_BASE_BRANCH}"
    json_get sha <<<"${out}"
}

# [... lines 1495-1769 cut: the remaining subcommands and dispatch ...]
