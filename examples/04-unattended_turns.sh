#!/usr/bin/env bash
# Full file: source `automation/lib/unattended_turns.sh` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). Hostnames, internal paths and logins redacted.
#
# unattended_turns.sh — sourced by the unattended runners (issue agent, QA
# validator, session review, content agent).
#
# A message with no tool call ends a `claude -p` run, and Opus 5.5 sometimes
# closes a turn with a progress report while work is still owed. The text in
# unattended_turns.md, appended to the system prompt, names the endings that
# are not wanted; each skill states when its own run is finished.
#
# unattended_turns_append <array-name> [dir ...]
#   Appends `--append-system-prompt <text>` to the named argument array. The
#   text is read from the first listed directory that holds
#   unattended_turns.md, then from this file's own directory. A missing or
#   empty file is a warning on stderr, never a failed run: the cycle is worth
#   more than the text.
_UNATTENDED_TURNS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

unattended_turns_append() {
    local -n _ut_args="$1"
    shift
    local _ut_dir _ut_text
    for _ut_dir in "$@" "${_UNATTENDED_TURNS_DIR}"; do
        [[ -r "${_ut_dir}/unattended_turns.md" ]] || continue
        _ut_text="$(cat "${_ut_dir}/unattended_turns.md")" || continue
        [[ -n "${_ut_text}" ]] || continue
        _ut_args+=(--append-system-prompt "${_ut_text}")
        return 0
    done
    printf 'WARN: unattended_turns.md not found or empty: the run starts without the turn-ending text\n' >&2
    return 0
}
