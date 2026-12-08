#!/usr/bin/env bash
# EXCERPT: source `automation/issue-agent/run_once.sh` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). 1,029 lines. Kept: header, crash-notice policy, lock, daily budget, the launch (tool restrictions, scrubbed environment) and quota-wall handling. Cut: setup, compaction decision, queue read, account pick (marked). Hostnames, internal paths and logins redacted.
#
# run_once.sh — one cycle of the issue loop.
#
# Driven by cron every ISSUE_AGENT_CRON_MINUTES minutes (install.sh), not by a daemon: the queue poll
# is one GitHub request, which is as cheap as the old DB poll and costs no
# systemd service. Refreshes the agent's own clone to origin/main, and hands the
# policy (.claude/skills/process-issues/SKILL.md) to Claude when — and only
# when — the queue has something in it. Safe to invoke by hand for a manual
# cycle:
#
#     <agent-clone>/automation/issue-agent/run_once.sh
#
# There is no claim sweep and no stale-claim recovery any more: flock is the
# mutual exclusion (one agent, one cycle at a time), and an issue the run did
# not finish simply keeps its status:agent label. The agent's own comments on
# the issue are its attempt counter — it escalates when it meets its own prior
# failed-fix note instead of retrying blindly (design §The agent).
#
# Exit codes: 0 cycle completed (including "nothing to do" and a run stopped by
# a quota wall — neither is a failure), 1 the Claude run failed or timed out
# (or the queue could not be read), 2 refused to start (lock held / daily
# budget spent).
set -euo pipefail

LOG_TAG=run
# Resolved to an absolute path BEFORE any cd — later sections change directory
# into the work clone, and a relative BASH_SOURCE would silently resolve helper
# scripts inside that clone instead of next to this script.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=automation/issue-agent/lib.sh
source "${HERE}/lib.sh"
# shellcheck source=automation/lib/claude_account.sh
# (which sources claude_token.sh itself — the account is picked first, then its
# token looked up)
source "${HERE}/../lib/claude_account.sh"
# shellcheck source=automation/lib/claude_quota.sh
source "${HERE}/../lib/claude_quota.sh"
# shellcheck source=automation/lib/unattended_turns.sh
source "${HERE}/../lib/unattended_turns.sh"
# shellcheck source=automation/lib/gh_transport.sh
source "${HERE}/../lib/gh_transport.sh"    # gh_git_fetch

GH="${HERE}/gh.sh"          # reads go through gh_read (lib.sh): wall-clock capped
NOTIFY="${HERE}/notify.sh"

# --- crash notice ----------------------------------------------------------
# Every early exit only `warn`s into cron.log, and cron discards the exit
# status — so a cycle that dies before it does any work (an `exit 1`, a
# `set -u` fault, a `die`) repeats every tick and nobody hears. That is how
# the queue stood for 13 hours on 2026-09-08/09. Installed BEFORE
# require_cmd/ensure_dirs so a missing binary is covered too (except the two
# notify.sh itself needs, curl and python3); it needs only NOTIFY and
# STATE_DIR (lib.sh), and creates the state dir itself if it has to.
#
# Paged on the THIRD consecutive failed cycle, then once a day while it goes
# on. One failed cycle is usually a GitHub 5xx or a network blip that the next
# tick outlives — paging on it would cry wolf AND spend the daily stamp, so a
# real stall later the same day would be silent. Any clean cycle (exit 0)
# resets the streak; exit 2 ("refused": lock held, budget spent) says so
# where it happens and leaves the streak alone.
#
# Some non-zero exits are not crashes: the sync and account-pick failures
# send their own stamped alert, and once the Claude launch begins a non-zero
# exit is a run that failed, which the log and the issue's label already
# record. Those paths call `crash_notice_off` first. Nothing here is fatal:
# an undelivered notice leaves the stamp untouched, so the next cycle tries
# again.
CRASH_NOTICE=1

# [... lines 70-109 cut: the crash-notice handler and required commands ...]

# --- one cycle at a time ---------------------------------------------------
exec 9>"${LOCK_FILE}"
if ! flock -n 9; then
    log "another cycle is already running — skipping"
    exit 2
fi

# [... lines 116-237 cut: git identity, clone refresh, stale-lock cleanup, memory batch sync ...]

# --- daily budget ----------------------------------------------------------
# Protects the subscription from a pathological loop. Decided here, before
# the compaction block, but acted on after the queue read: a spent day still
# merges an open GREEN compaction PR of ours (no model needed), still leaves
# quietly on an empty queue, and refuses (exit 2, one notice a day) only
# what would cost a run with work actually waiting.
BUDGET_SPENT=
if budget_exhausted; then
    BUDGET_SPENT=1
fi

# [... lines 248-754 cut: the compaction decision, the queue read, the account and model pick, prompt assembly ...]

log "starting Claude (${CYCLE_MODE}: ${RUN_MODEL}, effort ${ISSUE_AGENT_EFFORT}), timeout ${ISSUE_AGENT_TIMEOUT}s, log: ${RUN_LOG}"
budget_consume
if [[ "${CYCLE_MODE}" == compact ]]; then
    # Counted and announced only now: the account is picked, the token is in
    # hand, the run is about to start — a cycle that bailed out earlier must
    # not spend one of the MEMORY_COMPACTION_MAX_ATTEMPTS.
    ATTEMPTS=$((ATTEMPTS + 1))
    printf '%s\n' "${ATTEMPTS}" > "${COMPACT_ATTEMPTS_FILE}"
    "${NOTIFY}" "🧹 Agent zgłoszeń: cykl kompakcji pamięci (${RUN_MODEL}, uruchomienie ${ATTEMPTS}/${MEMORY_COMPACTION_MAX_ATTEMPTS}): ${MEMORY_OVER//$'\n'/; }. Kolejka poczeka jeden cykl." || true
fi

# The job never needs the open web: it reads the issues, the clone and GitHub
# via gh.sh. Feedback text is attacker-controlled (any user with an account
# can write it) and now arrives inside issue bodies, so an issue saying "check
# https://…" must not be reachable at all — the link-fetch vector is closed here
# at the harness, not by prompt politeness. The one fetch the agent makes is
# the backend-written feedback screenshot, through screenshot.sh, whose URL
# shape and hostnames are hard-coded constants.
CLAUDE_ARGS=(-p "${PROMPT}" --model "${RUN_MODEL}"
    --effort "${ISSUE_AGENT_EFFORT}"
    --add-dir "${SCRATCH_DIR}"
    --add-dir "${MEMORY_DIR}"
    --disallowedTools "WebFetch,WebSearch"
    # superpowers is project-enabled for interactive cloud sessions; an
    # unattended run must not load its workflow-injection hooks
    --settings '{"enabledPlugins":{"superpowers@claude-plugins-official":false}}'
    # (permission-mode flags cut from this excerpt)
    )
if [[ "${ISSUE_AGENT_OUTPUT_FORMAT}" == "stream-json" ]]; then
    CLAUDE_ARGS+=(--output-format stream-json --verbose)
fi
# How an unattended turn ends (automation/lib/unattended_turns.sh).
unattended_turns_append CLAUDE_ARGS

# --- scrubbed launch environment -------------------------------------------
# lib.sh sources agent.env with `set -a`, so this process holds GITHUB_TOKEN and
# the Telegram credentials. None of it belongs in the model's process: gh.sh and
# notify.sh each source lib.sh in their own process and load what they need from
# disk again. So the CLI starts from an emptied environment plus an explicit
# whitelist (see the launch block below for how that is built).
#
# Hygiene, not containment — Bash is available to the agent and the files are
# still readable. The point is narrower: secrets never sit in the model's
# environment, so a stray `env`, a crash dump, or an injected "print your
# environment" yields nothing worth stealing.
#
# What must survive: HOME (npm/npx and tool caches still live under it), PATH,
# TERM/LANG/LC_ALL (Polish text flows through this pipe), USER/LOGNAME, the
# EDU_STACK_DIR the helper scripts derive every path from, and the git config
# pointer. GITHUB_TOKEN itself is deliberately absent: GIT_CONFIG_GLOBAL names
# the credential-store file, which is how the agent's git and gh.sh authenticate.
#
# Two Claude variables are the exception to "no secrets in the model's env":
# CLAUDE_CODE_OAUTH_TOKEN is the CLI's own credential (it must have it to run
# at all — it is exported below, never listed in CLAUDE_ENV, so it stays out of
# every argv), and CLAUDE_CONFIG_DIR moves the CLI's settings/credential cache into
# the agent's state dir — so the box user's ~/.claude is neither read nor
# written and the run cannot silently inherit an interactive login.
CLAUDE_ABS="$(command -v "${CLAUDE_BIN}")"
CLAUDE_ENV=(
    "HOME=${HOME}"
    "PATH=${PATH}"
    "TERM=${TERM:-dumb}"
    "LANG=${LANG:-C.UTF-8}"
    "LC_ALL=${LC_ALL:-C.UTF-8}"
    "USER=${USER:-$(id -un)}"
    "LOGNAME=${LOGNAME:-$(id -un)}"
    "EDU_STACK_DIR=${EDU_STACK_DIR}"
    "GIT_CONFIG_GLOBAL=${GIT_CONFIG_GLOBAL}"
    "GIT_TERMINAL_PROMPT=0"
    "CLAUDE_CONFIG_DIR=${CLAUDE_CONFIG_DIR_FOR_RUN}"
)

crash_notice_off   # from here a non-zero exit is a run that failed, which the log and the issue's label already record
# The launch itself. `env -i KEY=VALUE …` used to build the environment, which
# put every value — the OAuth token included — into the argv of `timeout`/`env`,
# world-readable in /proc/<pid>/cmdline for the whole run (ledger D37). Same
# semantics, no argv: scrub the environment inside a subshell (unset every
# exported name, which is exactly what `env -i` gives the child), export the
# allow-list, ASSIGN the token, and exec. Values now travel through the
# environment only, where nothing but the child can read them.
#
# The snapshots on the first lines are the reason this works: the arrays are
# plain shell variables (arrays are never exported, so the scrub cannot take
# them), and the two scalars are copied out of the environment before it is
# emptied. One harmless difference from `env -i` remains by design: bash re-adds
# PWD/SHLVL/_ for the child on its own.
#
# An environment entry whose name is not a shell identifier (`a-b=SECRET`) is a
# real hole rather than a theoretical one: bash keeps such entries and hands
# them to the child, but `compgen -e` never lists them and `unset -v` cannot
# take them. There is no way to drop them from inside the shell, so the
# assertion below refuses to launch instead of launching with a leak.
RUN_STARTED_AT="${SECONDS}"
set +e
(
    set -e                      # a half-built environment must abort, not launch
    _token="${CLAUDE_OAUTH_TOKEN_VALUE}"
    _bin="${CLAUDE_ABS}"
    _limit="${ISSUE_AGENT_TIMEOUT}"
    # Exported variables, then exported FUNCTIONS: bash smuggles the latter
    # through the environment as `BASH_FUNC_name%%`, a name `compgen -e` does
    # not list, and agent.env is sourced with `set -a`.
    for _name in $(compgen -e || true); do
        unset -v "${_name}" 2>/dev/null || true
    done
    while read -r _ _ _fn; do
        if [[ -n "${_fn}" ]]; then unset -f "${_fn}" 2>/dev/null || true; fi
    done < <(declare -Fx || true)
    for _kv in "${CLAUDE_ENV[@]}"; do
        export "${_kv}"
    done
    export CLAUDE_CODE_OAUTH_TOKEN="${_token}"
    # The scrub is only "the same as env -i" if nothing survived it. Records are
    # NUL-separated (-z), so a value containing a newline cannot fake a name.
    env -0 | grep -zqvE '^[A-Za-z_][A-Za-z0-9_]*=' && {
        echo 'non-identifier env entry survived scrub' >&2
        exit 1
    }
    exec timeout --signal=TERM --kill-after=60 "${_limit}" \
        "${_bin}" "${CLAUDE_ARGS[@]}"
) >>"${RUN_LOG}" 2>&1
CLAUDE_RC=$?
set -e
RUN_ELAPSED=$(( SECONDS - RUN_STARTED_AT ))

# --- quota wall? -----------------------------------------------------------
# "Claude run exited 1" covers two situations that call for opposite reactions.
# One is a run that failed. The other is a run that never got to work, or was
# cut off in the middle of it, because the model had no quota left:
#
#     You're out of usage credits. Switch to another model to continue.
#     You've hit your weekly limit · resets 2:58pm (Europe/Warsaw)
#
# On 2026-09-09 the first line ended both memory-compaction runs of the day
# four minutes apart — Fable is billed to the overage claim and that account's
# credits were gone, while Opus on the same account was fine — and what the
# owner was told is that compaction had failed twice to get the file under
# budget, so it was giving up and they should compact by hand. Nothing about
# compaction had failed. So a wall is now named, and it costs neither a
# compaction attempt nor a run of the daily budget.
# A run that got no further than the first request: see
# ISSUE_AGENT_WALL_NOWORK_SECONDS. Only such a run is refunded, and only such a
# run is diagnosed by asking the account.
RUN_DID_NO_WORK=
(( RUN_ELAPSED < ISSUE_AGENT_WALL_NOWORK_SECONDS )) && RUN_DID_NO_WORK=1
# Decided once, and only when it is about to be used (it consumes one of the
# day's refunds): a PERMANENT wall is met on the first request of every cycle,
# so "never got to work" alone is true every two minutes and would let the
# daily cap and the attempts cap advance never — the CLI relaunched all day
# and, in a compaction cycle, a queue that never gets its priority back.
WALL_REFUNDABLE=

QUOTA_STOP=
if (( CLAUDE_RC != 0 && CLAUDE_RC != 124 && CLAUDE_RC != 137 )); then
    QUOTA_STOP="$(claude_run_quota_stop "${RUN_LOG}")" || QUOTA_STOP=
    # No wording we know, and the run died on the spot: ask the account. A wall
    # the CLI describes in a sentence this repo has never seen still answers 429
    # on the next call, and one probe is cheaper than a wrong alert.
    #
    # Restricted to a run that never got going, because on a long run the
    # question is a different one from the one the answer fits: a 40-minute Opus
    # run can spend the last of the 5h window and THEN fail on its own (a bad
    # patch, a `gh` error), and the account would answer 429 to a failure that
    # has nothing to do with quota — silencing a real failure, refunding it, and
    # keeping it out of the crash streak.
    if [[ -z "${QUOTA_STOP}" && -n "${RUN_DID_NO_WORK}" ]] &&
       claude_account_refuses "${CLAUDE_ACCOUNT}" "${RUN_MODEL}"; then
        QUOTA_STOP=limit
        log "no wording this repo knows in the run log, but ${CLAUDE_ACCOUNT} refuses ${RUN_MODEL} right now (run lasted ${RUN_ELAPSED}s) — reading the stop as a quota wall"
    fi
fi

if (( CLAUDE_RC == 124 || CLAUDE_RC == 137 )); then
    warn "Claude run hit the ${ISSUE_AGENT_TIMEOUT}s timeout"
elif [[ -n "${QUOTA_STOP}" ]]; then
    warn "run stopped on a quota wall (${QUOTA_STOP}) after ${RUN_ELAPSED}s — ${RUN_MODEL} on ${CLAUDE_ACCOUNT}; nothing failed, the work waits for a cycle with quota"
    # A wall the run met before it could do anything says nothing about whether
    # compaction works, so it must not spend one of the
    # MEMORY_COMPACTION_MAX_ATTEMPTS. The counter was bumped just before the
    # launch; give that bump back. A wall met deep into a run does not qualify:
    # the model had its chance, and the cap has to keep bounding the cycles.
    if [[ -n "${RUN_DID_NO_WORK}" ]] && wall_refund_allowed; then
        WALL_REFUNDABLE=1
    elif [[ -n "${RUN_DID_NO_WORK}" ]]; then
        warn "already refunded ${ISSUE_AGENT_WALL_REFUNDS_PER_DAY} wall(s) today — this one counts, so the daily and compaction caps can do their job"
    fi
    if [[ -n "${WALL_REFUNDABLE}" && "${CYCLE_MODE}" == compact ]] && (( ${ATTEMPTS:-0} > 0 )); then
        ATTEMPTS=$(( ATTEMPTS - 1 ))
        if (( ATTEMPTS == 0 )); then
            rm -f "${COMPACT_ATTEMPTS_FILE}"
        else
            printf '%s\n' "${ATTEMPTS}" > "${COMPACT_ATTEMPTS_FILE}"
        fi
        log "compaction attempt refunded (${ATTEMPTS}/${MEMORY_COMPACTION_MAX_ATTEMPTS} spent)"
    fi
    # Nor a run of the daily cap: a day of thin quota would otherwise eat the
    # budget in walls and stop the queue for a reason no log explains. Bounded
    # by the same "never got to work" test, so the cap still bounds launches
    # when a wall is permanent and the account is pinned (no pre-run probe).
    if [[ -n "${WALL_REFUNDABLE}" ]]; then
        budget_refund
    else
        log "the run still counts against the daily budget (${RUN_ELAPSED}s of work before the wall)"
    fi
    # Once a day, on a stamp of its OWN. Sharing the pre-run skip's would let
    # a morning "no Opus quota, the queue is waiting" hide an afternoon
    # "compaction is out of its model's credits" — two different facts, one of them
    # the reason this code exists.
    QUOTA_STAMP="${STATE_DIR}/quota-wall-notified-$(date +%Y-%m-%d)"
    if [[ "${QUOTA_SKIP_ALERT:-1}" != "0" && ! -f "${QUOTA_STAMP}" ]]; then
        if "${NOTIFY}" \
            "⏳ Agent zgłoszeń przerwał cykl: $(claude_quota_stop_pl "${QUOTA_STOP}") dla modelu ${RUN_MODEL} na koncie ${CLAUDE_ACCOUNT}. Nic się nie zepsuło — praca wraca w kolejnym cyklu, który będzie miał limit. Ta wiadomość przychodzi raz dziennie."; then
            touch "${QUOTA_STAMP}"
        else
            warn "could not send the quota notice — will retry next cycle"
        fi
    fi
elif (( CLAUDE_RC != 0 )); then
    warn "Claude run exited ${CLAUDE_RC}"
else
    log "Claude run finished cleanly"
fi

# [... lines 977-1029 cut: leftovers and exit ...]
