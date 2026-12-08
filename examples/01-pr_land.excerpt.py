#!/usr/bin/env python3
# EXCERPT: source `scripts/pr_land.py` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). Kept: the docstring, constants, session state and the three Claude Code hooks (PostToolUse, Stop, UserPromptSubmit). Cut: the watcher loop and GitHub helpers (lines 85-516 and smaller helpers, marked). Hostnames, internal paths and logins redacted.
"""pr_land.py -- drive a PR to merged, and wake the session the moment it needs work.

A PR is delivered when GitHub says MERGED, not when it is opened (owner ruling
2026-10-28-agents-land-their-prs). Run this in the BACKGROUND (Bash tool,
run_in_background: true) right after `gh pr create`, and again after every
exit that is not 0. Claude Code re-invokes the session when a background task
exits, so every exit below is a wake-up call with its next step printed.

Usage:
  scripts/pr_land.py <pr-number> [--watch-only] [--timeout S] [--interval S]
  scripts/pr_land.py hook post-tool-use|stop|user-prompt   (Claude Code hooks, JSON on stdin)

Landing (default): marks a draft ready, arms `gh pr merge --auto --squash` once
the current head's checks exist (never earlier: #1283 merged on the previous
head's green when re-armed seconds after a push), follows new heads instead of
exiting, and re-arms after a push disarmed it. `--watch-only` (a draft still
taking review fixes) never readies or arms; it wakes you on red or conflict and
when the head is green with nothing armed. A PR labelled `hold` (the owner asked
to wait, or it waits on an owner ruling) is never armed and is disarmed if it
was. A PR whose head repository is a fork is never readied or armed in either
mode: it is watched like `--watch-only` and its green is the owner's to merge by
hand (collaborator onboarding design 2026-11-06, section 4.8). A fork PR is green
only when the required checks (REQUIRED_CHECKS) passed on its head and the
`Protected paths` commit status says success.

In a contributor's clone `origin` is the fork and `upstream` the base repo: the
base repo of a PR is read from the PR's own URL, the clone's base repo from
`upstream` when that remote exists, and `upstream/main` is what a conflict is
judged and resolved against.

Exit codes (one `pr_land:` summary line, then `NEXT:` lines):
  0 merged                1 CI red, or CI never started on the head
  2 timeout, or green 20 min but GitHub has not merged (still open)
  3 closed unmerged, usage or GitHub API error
  5 merge conflict with main (GitHub cannot build the merge ref; no CI runs)
  6 green with nothing armed (watch-only, or a draft) -- land it or keep fixing
  7 held (label `hold`) and green: waits for the owner, nothing to do

Hooks (wired in .claude/settings.json; `EDU_PR_LAND_HOOKS=0` disables them):
  post-tool-use  registers every PR this session opens (`gh pr create`),
                 watches (pr_land.py) or disarms for a push (git_push_sha.sh),
                 subagents included (they share the parent's session_id).
  stop           blocks ending the turn while a registered PR is open, not
                 held, and no background task of this session runs pr_land.py
                 on it.
  user-prompt    tells the model when a registered PR merged, closed, went red
                 or conflicting since it last said so -- the net for a watcher
                 that died with the context.
State: ${XDG_STATE_HOME:-~/.local/state}/edu-platform/pr-land/<session_id>.json
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HOLD_LABEL = "hold"
GREEN = {"success", "neutral", "skipped"}
NO_CHECKS_GRACE = 300       # a head with no check run after this is "CI never started"
ARMED_GREEN_GRACE = 1200    # armed + green + still open after this is worth a look
MAX_STOP_BLOCKS = 3         # per PR; after this the stop goes through with a warning to the owner
#: The ruleset's required check runs; it also requires PROTECTED_PATHS. A fork
#: PR is green only when each passed on its head (a same-repo PR is armed, so
#: GitHub itself enforces them).
REQUIRED_CHECKS = ("Backend tests", "Frontend tests", "Playwright e2e")
#: Posted as a commit status, not a check run, by .github/workflows/protected-paths.yml.
PROTECTED_PATHS = "Protected paths"

EXIT_MERGED, EXIT_RED, EXIT_TIMEOUT, EXIT_ERROR = 0, 1, 2, 3
EXIT_CONFLICT, EXIT_GREEN_UNARMED, EXIT_HELD = 5, 6, 7


# [... lines 85-516 cut: GitHub helpers and the background watcher loop (arm auto-merge, follow new heads, conflict and red handling) ...]

WATCHERS = ("pr_land.py", "pr_wait.sh", "merge_on_green.sh")  # the last two are shims over pr_land.py
#: What makes a PR this session's to land: it opened it, started a watcher on
#: it, or disarmed it for a push (git_push_sha.sh prints the URL then). Reading,
#: readying or disarming someone else's PR does not. The PostToolUse entry in
#: .claude/settings.json greps the raw payload for these names before starting
#: Python (~130 ms per Bash call otherwise); a new name goes in both places
#: (pinned by test_post_tool_use_prefilter_passes_every_pr_command).
PR_COMMAND = re.compile(r"\bgh\s+pr\s+create\b|\b(?:pr_land\.py|pr_wait\.sh|merge_on_green\.sh|git_push_sha\.sh)\b")
URL_COMMAND = re.compile(r"\bgh\s+pr\s+create\b|\bgit_push_sha\.sh\b")
PR_URL = re.compile(r"github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)")
#: Flags that take a value, so the token after them is not the PR.
VALUE_FLAGS = {"--timeout", "--interval"}

# [... lines 529-568 cut: command parsing ...]

def state_path(session_id: str) -> Path:
    base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    safe = re.sub(r"[^\w.-]", "_", session_id) or "unknown"
    return base / "edu-platform" / "pr-land" / f"{safe}.json"


def load_state(session_id: str) -> dict:
    try:
        return json.loads(state_path(session_id).read_text())
    except (OSError, ValueError):
        return {"prs": {}}


@contextlib.contextmanager
def session_state(session_id: str):
    """Load, yield for changes, save -- under an exclusive lock, because
    parallel subagents share the parent's session_id and their hooks run at
    the same moment (a lost write is a PR the Stop hook never sees). Do the
    GitHub calls before entering, not inside."""
    p = state_path(session_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = load_state(session_id)
        yield state
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=p.stem, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump(state, f, indent=1, sort_keys=True)
        os.replace(tmp, p)


# [... lines 599-642 cut: remote and repo resolution ...]

def hook_post_tool_use(payload: dict) -> int:
    command = (payload.get("tool_input") or {}).get("command") or ""
    response = payload.get("tool_response") or {}
    if isinstance(response, dict):
        output = f"{response.get('stdout') or ''}\n{response.get('stderr') or ''}"
    else:
        output = str(response)
    prs = prs_in(command, output, this_repo(REPO_ROOT))
    if not prs:
        return 0
    with session_state(payload.get("session_id") or "unknown") as state:
        for n in prs:
            state["prs"].setdefault(str(n), {"registered": int(time.time()), "final": False,
                                             "blocks": 0, "reported": ""})
    return 0


def watched_prs(background_tasks: list[dict]) -> set[int]:
    out: set[int] = set()
    for t in background_tasks or []:
        if t.get("type") == "shell" and t.get("status") == "running":
            out |= pr_args(t.get("command") or "")
    return out


def _view_or_none(n: int) -> dict | None:
    try:
        return pr_view(n, cwd=REPO_ROOT)
    except GhError:
        return None


def _stop_probe(n: int) -> tuple[dict | None, str | None]:
    """(view, fork CI state). The fork state is read only for an open, unheld,
    non-conflicting fork PR -- the one case where green lets the turn end --
    and is None when it could not be read (unknown blocks, like red)."""
    view = _view_or_none(n)
    if (view is None or view["state"] != "OPEN" or is_held(view) or not is_fork_pr(view)
            or is_conflicting(view)):
        return view, None
    repo = base_repo(view) or this_repo(REPO_ROOT)
    if repo is None:
        return view, None
    try:
        return view, fork_checks(repo, view["headRefOid"])[0]
    except (GhError, ValueError):
        return view, None


def _open_prs(session_id: str) -> list[int]:
    return [int(n) for n, e in load_state(session_id)["prs"].items() if not e.get("final")]


def hook_stop(payload: dict) -> int:
    sid = payload.get("session_id") or "unknown"
    open_prs = _open_prs(sid)
    if not open_prs or "background_tasks" not in payload:
        return 0  # no registered PR, or a Claude Code too old to report background tasks: fail open
    watched = watched_prs(payload.get("background_tasks") or [])
    unwatched = [n for n in open_prs if n not in watched]
    # Every GitHub call happens here, before the session lock is taken.
    with ThreadPoolExecutor(max_workers=4) as pool:
        probes = dict(zip(unwatched, pool.map(_stop_probe, unwatched)))
    blocking, forks, given_up = [], set(), []
    with session_state(sid) as state:
        for n in unwatched:
            entry = state["prs"].get(str(n))
            view, fork_ci = probes[n]
            if entry is None or view is None:
                continue  # GitHub unreachable: fail open
            if view["state"] != "OPEN":
                entry["final"] = True
                continue
            if is_held(view):
                entry["blocks"] = 0
                continue
            if is_fork_pr(view):
                # A fork PR is the owner's to merge by hand: open, green and
                # mergeable rests like held; red, conflicting, pending or
                # unreadable CI still blocks.
                if fork_ci == "success" and not is_conflicting(view):
                    entry["blocks"] = 0
                    continue
                forks.add(n)
            entry["blocks"] = entry.get("blocks", 0) + 1
            (given_up if entry["blocks"] > MAX_STOP_BLOCKS else blocking).append(n)
        for n in watched:
            if str(n) in state["prs"]:
                state["prs"][str(n)]["blocks"] = 0
    if blocking:
        own = [n for n in blocking if n not in forks]
        parts = []
        if own:
            lst = ", ".join(f"#{n}" for n in own)
            parts.append(
                f"PR {lst} is open and nothing in this session is watching it. Delivery ends when GitHub "
                "says MERGED (2026-10-28-agents-land-their-prs). Start the watcher with run_in_background: "
                + "; ".join(f"`scripts/pr_land.py {n}`" for n in own)
                + " (add --watch-only while review fixes are still coming). It arms auto-merge and wakes you "
                "on red, conflict or merge. Only if the owner asked to hold it, or it waits on an owner ruling "
                "you are escalating now: `gh pr edit <n> --add-label hold` and say so.")
        fork_list = [n for n in blocking if n in forks]
        if fork_list:
            lst = ", ".join(f"#{n}" for n in fork_list)
            parts.append(
                f"Fork PR {lst} is open and not green yet (red, conflicting, or its checks are still running "
                "or unreadable), and nothing in this session is watching it. Nothing arms a fork PR: the "
                "owner merges it by hand once green. Start the watcher with run_in_background: "
                + "; ".join(f"`scripts/pr_land.py {n} --watch-only`" for n in fork_list)
                + "; it wakes you on red, conflict or green, and a green fork PR lets the turn end.")
        print(json.dumps({"decision": "block", "reason": " ".join(parts)}))
        return 0
    if given_up:
        lst = ", ".join(f"#{n}" for n in given_up)
        print(json.dumps({"systemMessage": f"pr_land: PR {lst} is open and unwatched; the agent ended its "
                                           "turn anyway after repeated reminders."}))
    return 0


# [... lines 761-793 cut: per-PR status lines ...]

def hook_user_prompt(payload: dict) -> int:
    sid = payload.get("session_id") or "unknown"
    open_prs = _open_prs(sid)
    if not open_prs:
        return 0
    repo = this_repo(REPO_ROOT)
    with ThreadPoolExecutor(max_workers=4) as pool:
        lines = list(pool.map(lambda n: _pr_status_line(n, _view_or_none(n), repo), open_prs))
    messages = []
    with session_state(sid) as state:
        for n, line in zip(open_prs, lines):
            entry = state["prs"].get(str(n))
            if line is None or entry is None:
                continue
            key, msg = line
            if key in ("merged", "closed"):
                entry["final"] = True
            if entry.get("reported") != key:
                entry["reported"] = key
                messages.append(msg)
    if messages:
        print("pr_land status of this session's PRs:\n" + "\n".join(f"- {m}" for m in messages))
    return 0


HOOKS = {"post-tool-use": hook_post_tool_use, "stop": hook_stop, "user-prompt": hook_user_prompt}


def run_hook(name: str) -> int:
    if os.environ.get("EDU_PR_LAND_HOOKS") == "0":
        return 0
    global GH_TIMEOUT
    GH_TIMEOUT = 10
    try:
        payload = json.load(sys.stdin)
        return HOOKS[name](payload)
    except Exception as e:  # fail open: a hook bug must not wedge every session
        print(f"pr_land hook {name} failed open: {e}", file=sys.stderr)
        return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["hook"]:
        if len(argv) != 2 or argv[1] not in HOOKS:
            print(f"usage: pr_land.py hook {{{'|'.join(HOOKS)}}}", file=sys.stderr)
            return EXIT_ERROR
        return run_hook(argv[1])
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("pr", help="PR number or URL (the Stop hook matches the number)")
    ap.add_argument("--watch-only", action="store_true",
                    help="never ready or arm; wake on red, conflict, or green-with-nothing-armed")
    ap.add_argument("--timeout", type=int, default=4 * 3600)
    ap.add_argument("--interval", type=int, default=45)
    args = ap.parse_args(argv)
    try:
        return watch(args.pr, args.watch_only, args.timeout, args.interval)
    except KeyboardInterrupt:
        return finish(EXIT_ERROR, "interrupted")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
