#!/usr/bin/env python3
# EXCERPT: source `.claude/hooks/bash_guard.py` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). 916 lines, tested by backend/tests/test_bash_guard_hook.py. Kept: the docstring, constants, the git and kill rules, the raw-text fallback, check() and main(). Cut: the tokenizer and the other rules (marked). Hostnames, internal paths and logins redacted.
"""PreToolUse guard for the Bash tool: CLAUDE.md shell rules, enforced.

Every rule here used to be a prose line an agent had to remember. A blocked
command exits 2 with ``bash_guard[<rule>]: <what to do instead>`` on stderr,
which Claude Code hands back to the model as the reason. Anything unexpected
(bad JSON, a tokenizer error) fails OPEN — a guard bug must never brick every
session in the repo.

Scope is deliberately the rules that hold in EVERY checkout. The shared-main-
checkout rules (``checkout -b``, ``add -A``, ``reset --hard`` …) are still
prose in CLAUDE.md: the issue agent, QA validator and session-review runners
legitimately run those in their own disposable clones.

Run the tests: ``backend/tests/test_bash_guard_hook.py``.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys

# Typographic quotes look like shell quotes and are not, so they are blocked
# anywhere. Polish diacritics are blocked only where a second shell re-parses
# the text (the remote command of ssh, `bash -c`, `su -c`, a heredoc fed to
# one of them, or a pipe into a shell): a local `grep 'zolw'` with real
# diacritics is fine, and so are `docker exec` / `incus exec` argv and
# `remote_exec.sh` (base64 transport). Owner decision 2026-10-03-shell-non-ascii-narrowed.
TYPOGRAPHIC_QUOTES = set("„”“‘’«»‚")
POLISH_LETTERS = set("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ")
SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
SSH_ARG_OPTS = {"-b", "-c", "-D", "-E", "-e", "-F", "-I", "-i", "-J", "-L", "-l", "-m", "-O", "-o", "-p", "-Q", "-R", "-S", "-W", "-w"}

#: Wrapper programs and, per wrapper, the options that take a separate argument
#: (`sudo -u dev`, `nice -n 5`). Boolean flags (`sudo -n`, `time -p`) take none.
WRAPPERS = {
    "sudo": {"-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U", "-T"},
    "env": {"-u", "-C", "-S"},
    "time": {"-f", "-o"},
    "nice": {"-n"},
    "timeout": {"-s", "-k"},
    "command": set(),
    "nohup": set(),
    "exec": {"-a"},
}
#: Wrappers that take one positional argument before the command (`timeout 60 cmd`).
WRAPPER_POSITIONAL = {"timeout"}

# `<<'EOF'` / `<<"EOF"` / `<<-'EOF'`: the body is literal, so it is data, not
# shell — strip it before any rule looks at the command.
# An unterminated heredoc runs to the end of the input, as in bash.
QUOTED_HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"])([A-Za-z_][A-Za-z0-9_]*)\1[^\n]*\n(?:.*?\n[ \t]*\2[ \t]*(?=\n|$)|.*\Z)", re.S)
ANY_HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[^\n]*\n(?:.*?\n[ \t]*\2[ \t]*(?=\n|$)|.*\Z)", re.S)


class Block(Exception):
    def __init__(self, rule: str, message: str):
        super().__init__(message)
        self.rule = rule
        self.message = message


# [... lines 64-199 cut: quote-aware tokenizer: heredocs, comments, redirections, segments, wrapper stripping ...]

def check_git(args: list[str]) -> None:
    sub, rest = _git_subcommand(args)
    if sub == "push":
        for a in rest:
            if re.fullmatch(r"\+?(HEAD|@):(refs/heads/)?main", a):
                raise Block(
                    "push-head-main",
                    "never push HEAD:main — HEAD moves under concurrent sessions. "
                    "Record the SHA right after the commit and push it: "
                    "scripts/git_push_sha.sh --main (or c=$(git rev-parse HEAD); git push origin \"$c\":main).",
                )
    elif sub == "stash":
        # The stash stack is shared by every worktree of the repo.
        # `git stash 2>&1` is a bare stash: a redirection is no stash action or
        # ref. Dropped here only: shlex unquotes a quoted ">", so filtering
        # every rule's words would let `git push origin ">" HEAD:main` hide its
        # refspec as a "redirection target". Here a wrongly dropped word can
        # only make the stash look barer, i.e. block more, never less.
        rest = _drop_redirections(rest)
        action = rest[0] if rest and not rest[0].startswith("-") else "push"
        has_message = any(a in ("-m", "--message") or a.startswith("--message=") or
                          (a.startswith("-") and not a.startswith("--") and "m" in a[1:])
                          for a in rest)
        bare_drop = action == "drop" and not [a for a in rest[1:] if not a.startswith("-")]
        if action in ("pop", "save", "clear") or bare_drop or (action == "push" and not has_message):
            raise Block(
                "shared-stash",
                "the git stash stack is shared with every worktree and session; bare stash / pop / drop / clear "
                "can take another session's work. Prefer a WIP commit; if you must stash: "
                "git stash push -u -m '<unique-tag>', capture its SHA from `git stash list --format='%H %gs'`, "
                "restore with `git stash apply <sha>`.",
            )
    elif sub == "checkout" and "--theirs" in rest:
        raise Block(
            "checkout-theirs",
            "`git checkout --theirs <file>` discards ALL your edits to that file. "
            "Use `git checkout -m <file>` and resolve the hunks.",
        )


# [... lines 239-345 cut: shell re-parse detection (ssh, bash -c, a heredoc or pipe feeding a shell) ...]

COMPUTED_KILL_HOW = (
    "kill only PIDs you recorded when you started the process: `cmd & pid=$!` "
    "then `kill \"$pid\"` (or a literal PID you read off `ps` yourself). A PID list "
    "computed by ps/awk/pgrep/xargs once matched nearly every process on the box "
    "and took down the owner's session and its siblings (2026-10-10); `kill -1` / "
    "`kill 0` / a negative PID target whole process groups."
)
#: Signal options of `kill` that take a separate argument (`kill -s TERM 123`).
KILL_ARG_OPTS = {"-s", "-n"}


def check_kill(args: list[str]) -> None:
    """`kill` takes literal PIDs, `$!`, `%job` or a plain `$var` — never a
    command substitution, `-1`, `0` or a negative (process-group) target."""
    i = 0
    past_options = False
    signal_given = False
    while i < len(args):
        a = args[i]
        if not past_options and a == "--":
            past_options = True
        elif not past_options and a in KILL_ARG_OPTS:
            signal_given = True
            i += 1
        elif not past_options and a in ("-l", "-L"):
            return
        elif (not past_options and not signal_given
              and re.fullmatch(r"-([A-Za-z][A-Za-z0-9+]*|[0-9]+)", a) and a != "-1"):
            signal_given = True  # a signal: -9, -TERM, -SIGKILL, -RTMIN+1
        elif "$(" in a or "`" in a or a == "$":
            raise Block("computed-kill", COMPUTED_KILL_HOW)
        elif re.fullmatch(r"-?[0-9]+", a):
            if int(a) <= 1:
                raise Block("computed-kill", COMPUTED_KILL_HOW)
            past_options = True
        else:
            past_options = True
        i += 1


# [... lines 385-704 cut: npm through a symlink, the per-segment rules, PID-list and rm-path context checks ...]

#: Raw-text stand-ins for the highest-stakes rules, used only when shlex cannot
#: tokenize the command (an unbalanced quote) — the hook used to fail open there
#: and skip every rule. An unquoted-heredoc body is exempt from the parse errors,
#: so a plain apostrophe in a heredoc never reaches this.
_FALLBACK_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(?:pkill|killall)\b"), "pattern-kill"),
    (re.compile(r"\bkill\s+(?:-1\b|0\b|-[0-9]|\$\(|`)"), "computed-kill"),
    (re.compile(r"\bpush\b[^\n]*HEAD:main"), "push-head-main"),
    (re.compile(r"\bgit stash(?:[ \t]+(?:pop|save|clear)\b|(?: drop)?[ \t]*(?=$|;|&|\n))", re.M), "shared-stash"),
    (re.compile(r"(?<![\w./-])rm\b[^\n;&|]*\$(?!\{\w+:\?)"), "rm-variable-path"),
    (re.compile(r"\bcheckout\b[^\n;&|]*--theirs\b"), "checkout-theirs"),
]
#: Polish letters matter even in an unparseable command when a second shell
#: would re-parse the text.
_FALLBACK_REPARSE = re.compile(r"ssh | -c |\|&? *(?:ba|z|da)?sh\b|^[ \t]*(?:ba)?sh[ \t]*<<", re.M)


def _fallback_scan(command: str) -> None:
    """Raw-text rules for a command shlex cannot parse. Blocks with the matched
    rule; with nothing high-stakes in the text it fails open, as before."""
    for pattern, rule in _FALLBACK_RULES:
        if pattern.search(command):
            raise Block(
                rule,
                "the command does not parse (an unbalanced quote?), so only a raw-text scan ran and it matched "
                f"the {rule} rule; rewrite the command without the apostrophe.",
            )
    if POLISH_LETTERS & set(command) and _FALLBACK_REPARSE.search(command):
        letters = "".join(sorted(c for c in command if c in POLISH_LETTERS))
        raise Block(
            "non-ascii-nested",
            f"the command does not parse (an unbalanced quote?) and Polish diacritics ({letters}) sit in text "
            "a second shell would re-parse; rewrite the command without the apostrophe.",
        )


# [... lines 740-833 cut: heredoc-to-file detection ...]

def check(command: str, cwd: str, env: dict) -> None:
    # The typographic-quote scan is raw text and never raises, so it runs ahead
    # of anything that parses: an unbalanced quote must not switch it off.
    how = ("Write the text to a file with the Write tool and have the command read it "
           "(git commit -F, gh --body-file, grep -f, python script.py), or use a heredoc with a quoted delimiter.")
    literal_free = _strip_heredocs(command, QUOTED_HEREDOC)
    quotes = sorted({c for c in literal_free if c in TYPOGRAPHIC_QUOTES})
    if quotes:
        raise Block("typographic-quotes", f"typographic quotes inline in a Bash command ({''.join(quotes)}). {how}")
    try:
        check_kill_context(command)
        check_delete_context(command)
        _scan_shells(command, cwd, env, how)
    except ValueError:
        _fallback_scan(command)
    # Last: every higher-stakes rule above names its own fix first.
    check_heredoc_writes(command)


def _scan_shells(command: str, cwd: str, env: dict, how: str) -> None:
    """The diacritics rule and the per-segment rules, over parsed segments."""
    has_letters = any(c in POLISH_LETTERS for c in command)
    effective_cwd = cwd
    subshells: list[str] = []
    stages: list[list[str]] = []  # pipeline stages whose heredoc a later stdin shell would re-parse
    for sep, item in _segments_with_seps(_strip_heredocs(command, ANY_HEREDOC)):
        if item == "(":
            subshells.append(effective_cwd)
            continue
        if item == ")":
            effective_cwd = subshells.pop() if subshells else effective_cwd
            continue
        if has_letters:
            texts: list[str] = []
            if _reparses(item):
                # A heredoc fed to the nested shell is parsed again too, so look at
                # the raw command, bodies included.
                text = " ".join(t for t in item if not t.startswith("<<"))
                if _stdin_is_shell(item):
                    text += " " + _heredoc_bodies(command, item)
                texts.append(text)
            if sep in PIPES and _shell_reads_stdin(item):
                # `cat <<EOF | bash`: the shell at the right end parses the left
                # stages' heredoc bodies, so they are scanned as nested text too.
                for stage in stages:
                    texts.append(" ".join(t for t in stage if not t.startswith("<<"))
                                 + " " + _heredoc_bodies(command, stage))
            letters = {c for text in texts for c in text if c in POLISH_LETTERS}
            if letters:
                raise Block(
                    "non-ascii-nested",
                    f"Polish diacritics ({''.join(sorted(letters))}) in a command a second shell re-parses "
                    f"(ssh, bash -c, su -c, a heredoc or pipe feeding a shell). {how}",
                )
        if sep not in PIPES:
            stages = []
        stages.append(item)
        stripped = _strip_prefix(item)
        if stripped[:1] == ["cd"]:
            if len(stripped) > 1:
                effective_cwd = os.path.join(effective_cwd, os.path.expanduser(stripped[1]))
            continue
        check_segment(item, effective_cwd, env)


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        if payload.get("tool_name") != "Bash":
            return 0
        command = (payload.get("tool_input") or {}).get("command") or ""
        cwd = payload.get("cwd") or os.getcwd()
        check(command, cwd, dict(os.environ))
    except Block as b:
        print(f"bash_guard[{b.rule}]: {b.message}", file=sys.stderr)
        return 2
    except Exception:  # fail open: a guard bug must not block every command
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
