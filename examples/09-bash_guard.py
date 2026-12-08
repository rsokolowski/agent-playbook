#!/usr/bin/env python3
# Full file: source .claude/hooks/bash_guard.py in the private Umiesz repo, as of 2026-11-13. Internal hostnames, paths and logins redacted.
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


def _strip_heredocs(command: str, pattern: re.Pattern) -> str:
    # Keep the `<<…` line (it is part of the command), drop the body.
    return pattern.sub(lambda m: m.group(0).split("\n", 1)[0], command)


def _strip_comments(command: str) -> str:
    """Drop `# …` to end of line where the shell would: unquoted, at a word start."""
    out: list[str] = []
    quote = None
    prev = " "
    i = 0
    while i < len(command):
        ch = command[i]
        if ch == "\\" and quote != "'" and i + 1 < len(command):
            out.append(command[i:i + 2])
            prev = "x"
            i += 2
            continue
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and prev in " \t\n;&|()":
            while i < len(command) and command[i] != "\n":
                i += 1
            continue
        out.append(ch)
        prev = ch
        i += 1
    return "".join(out)


#: The operators that join pipeline stages (`|&` pipes stderr too).
PIPES = ("|", "|&")


def _escape_redirect_amps(command: str) -> str:
    """Backslash the `&` of a redirection (`2>&1`, `>&2`, `<&3`, `&>log`) so the
    lexer keeps it inside the word instead of reading a background `&` that
    would cut the pipeline (`cat <<EOF 2>&1 | bash` is still one pipeline)."""
    out: list[str] = []
    quote = None
    prev = " "
    i = 0
    while i < len(command):
        ch = command[i]
        if ch == "\\" and quote != "'" and i + 1 < len(command):
            out.append(command[i:i + 2])
            prev = "x"
            i += 2
            continue
        if quote:
            if ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "&" and (prev in "<>" or (command[i + 1:i + 2] == ">" and prev not in "&|")):
            out.append("\\&")
            prev = ch
            i += 1
            continue
        out.append(ch)
        prev = ch
        i += 1
    return "".join(out)


def _segments_with_seps(command: str) -> list[tuple[str, list]]:
    """Simple commands (token lists), quote-aware, with "(" / ")" markers kept
    so a `cd` inside a subshell does not leak out of it. Each segment carries
    the operator (`;`, `|`, `&&`, a newline) that joined it to the previous
    one, so a caller can tell a pipeline stage from a fresh command."""
    command = _escape_redirect_amps(_strip_comments(command.replace("\\\n", " ")))
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|\n()")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    items: list = [[]]
    seps: list[str] = [""]
    for token in lexer:
        if token and set(token) <= set(";&|\n()"):
            for paren in (c for c in token if c in "()"):
                items += [paren, []]
                seps += ["", ""]
            items.append([])
            seps.append("".join(c for c in token if c in ";&|\n"))
        else:
            items[-1].append(token)
    return [(sep, seg) for sep, seg in zip(seps, items) if seg]


def _segments(command: str) -> list:
    """The segments of `_segments_with_seps` without their joining operators."""
    return [seg for _, seg in _segments_with_seps(command)]


def _strip_prefix(tokens: list[str]) -> list[str]:
    """Drop `VAR=value` assignments and wrappers like sudo/env/timeout, with their options."""
    i = 0
    wrapper = None
    positional_due = False
    while i < len(tokens):
        t = tokens[i]
        if os.path.basename(t) in WRAPPERS:
            wrapper = os.path.basename(t)
            positional_due = wrapper in WRAPPER_POSITIONAL
            i += 1
        elif re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", t):
            i += 1
        elif wrapper and t.startswith("-"):
            i += 2 if t in WRAPPERS[wrapper] else 1
        elif positional_due:
            positional_due = False
            i += 1
        else:
            break
    return tokens[i:]


def _git_subcommand(args: list[str]) -> tuple[str | None, list[str]]:
    """Skip git's global options; return (subcommand, its arguments)."""
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-C", "-c", "--git-dir", "--work-tree", "--namespace"):
            i += 2
            continue
        if a.startswith("-"):
            i += 1
            continue
        return a, args[i + 1:]
    return None, []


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


def _cwd_is(cwd: str, name: str) -> bool:
    return os.path.basename(os.path.normpath(cwd)) == name


def _has_c_option(opts: list[str]) -> bool:
    """True when the shell's option run holds a `-c`-style option (`-c`, `-lc`)."""
    for opt in opts:
        if not opt.startswith("-"):
            return False
        if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", opt):
            return True
    return False


def _reads_stdin_from(opts: list[str]) -> bool:
    """True when the shell these options follow takes its script from stdin:
    no script operand (redirections and their targets are not operands)."""
    expect_target = False
    for opt in opts:
        if expect_target:
            expect_target = False
            continue
        if re.fullmatch(r"&?[0-9]*[<>]+", opt):
            expect_target = True  # a bare `>` / `<<`: the next word is its target
        elif re.match(r"&?[0-9]*[<>]", opt):
            pass  # `>log`, `2>&1`, `<<EOF`: the target is glued to the operator
        elif opt in ("-o", "+o", "-O", "+O"):
            expect_target = True  # `-o pipefail`: the next word is the option's name
        elif re.fullmatch(r"-[A-Za-z]*s[A-Za-z]*", opt):
            return True  # `-s`: the script is stdin whatever operands follow
        elif opt.startswith(("-", "+")):
            pass
        else:
            return False
    return True


def _reparses(tokens: list[str]) -> bool:
    """True when a second shell parses this command's arguments or stdin heredoc."""
    tokens = _strip_prefix(tokens)
    if not tokens:
        return False
    prog = os.path.basename(tokens[0])
    if prog == "ssh" or (prog == "su" and "-c" in tokens):
        return True
    # a shell with -c re-parses its argument, wherever it sits in the line
    for i, t in enumerate(tokens):
        if os.path.basename(t) in SHELLS and _has_c_option(tokens[i + 1:]):
            return True
    # a bare one re-parses stdin
    return _bare_shell(tokens)


def _bare_shell(tokens: list[str]) -> bool:
    """The command word (wrappers already stripped) is a shell with no `-c` and
    no script operand, so it takes its script from stdin. Only the command word
    counts: `tool --shell bash` or `echo x sh` name a shell, they do not run one."""
    if not tokens or os.path.basename(tokens[0]) not in SHELLS:
        return False
    opts = tokens[1:]
    return not _has_c_option(opts) and _reads_stdin_from(opts)


def _shell_reads_stdin(tokens: list[str]) -> bool:
    """A bare shell in this command takes its script from stdin — `bash <<EOF`,
    or a `… | bash` stage, so whatever reaches its stdin is code it will parse."""
    return _bare_shell(_strip_prefix(tokens))


def _heredoc_bodies(command: str, tokens: list[str]) -> str:
    """The bodies of the heredocs this command's own `<<DELIM` tokens open."""
    bodies = []
    for i, t in enumerate(tokens):
        if t in ("<<", "<<-") and i + 1 < len(tokens):
            t = "<<" + tokens[i + 1]          # `<< 'EOF'`: the delimiter is the next token
        m = re.fullmatch(r"<<-?([A-Za-z_][A-Za-z0-9_]*)", t)
        if not m:
            continue
        delim = re.escape(m.group(1))
        body = re.search(r"(?<!<)<<(?!<)-?\s*(['\"]?)" + delim + r"\1[^\n]*\n(.*?)(?:\n[ \t]*" + delim + r"[ \t]*(?=\n|$)|\Z)",
                         command, re.S)
        if body:
            bodies.append(body.group(2))
    return " ".join(bodies)


def _stdin_is_shell(tokens: list[str]) -> bool:
    """A heredoc on this command reaches a shell: `ssh host` with no remote
    command (the login shell reads stdin) or any shell program in the line."""
    tokens = _strip_prefix(tokens)
    if any(os.path.basename(t) in SHELLS for t in tokens):
        return True
    if os.path.basename(tokens[0]) != "ssh":
        return False
    words, i = [], 1
    while i < len(tokens):
        t = tokens[i]
        if t in SSH_ARG_OPTS:
            i += 2
            continue
        if not t.startswith(("-", "<<")):
            words.append(t)
        i += 1
    return len(words) <= 1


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


#: npm subcommands that write node_modules (aliases included).
NPM_INSTALLS = {"ci", "clean-install", "install-clean", "ic", "isntall", "install", "i", "in", "add", "update", "up", "upgrade"}


def _npm_installs_through_a_link(args: list[str], cwd: str) -> bool:
    """`npm [--prefix X] ci|install …` whose target node_modules is a symlink."""
    prefix = None
    sub = None
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--prefix", "-C") and i + 1 < len(args):
            prefix = args[i + 1]
            i += 2
            continue
        if a.startswith("--prefix="):
            prefix = a.split("=", 1)[1]
        elif not a.startswith("-") and sub is None:
            sub = a
        i += 1
    if sub not in NPM_INSTALLS:
        return False
    target = os.path.join(cwd, os.path.expanduser(prefix)) if prefix else cwd
    return os.path.islink(os.path.join(target, "node_modules"))


def check_segment(tokens: list[str], cwd: str, env: dict) -> None:
    tokens = _strip_prefix(tokens)
    if not tokens:
        return
    prog = os.path.basename(tokens[0])
    args = tokens[1:]

    if prog == "git":
        check_git(args)
    elif prog in ("pkill", "killall"):
        raise Block(
            "pattern-kill",
            "pattern kills match the harness's own wrapper processes (and once took PID 1). "
            "Record the PID when you start a process and `kill <pid>` exactly that.",
        )
    elif prog == "kill":
        check_kill(args)
    elif prog == "xargs" and any(os.path.basename(a) == "kill" for a in args):
        raise Block("computed-kill", COMPUTED_KILL_HOW)
    elif prog == "npx" and args[:1] == ["jest"] and _cwd_is(cwd, "frontend"):
        raise Block("frontend-jest", "bare `npx jest` fails with fake SyntaxErrors here; run `npm test -- --watchAll=false`.")
    elif prog == "npx" and args[:1] == ["playwright"] or prog == "playwright":
        pw = args[1:] if prog == "npx" else args
        if pw[:1] == ["install"]:
            raise Block(
                "playwright-install",
                "do not run `playwright install`: Chromium is pre-installed (PLAYWRIGHT_BROWSERS_PATH). "
                "The agents' Firefox builds come from automation/lib/firefox_update.sh --install (run by "
                "their install.sh); the Firefox probe's from scripts/firefox_probe/fetch.sh.",
            )
        if pw[:1] == ["test"]:
            has_reporter = any(a.startswith("--reporter") for a in pw)
            has_config = any(a in ("-c", "--config") or a.startswith("--config=") for a in pw)
            if not has_reporter and not has_config:
                raise Block(
                    "playwright-reporter",
                    "the default HTML reporter hangs automation; add --reporter=dot (or list).",
                )
    elif prog == "npm" and _npm_installs_through_a_link(args, cwd):
        raise Block(
            "npm-install-symlink",
            "this node_modules is a symlink into another checkout; `npm ci` / `npm install` follows it "
            "and empties the donor's node_modules, breaking every worktree linked to it (twice on 2026-11-12). "
            "Replace the link first: `rm <dir>/node_modules` (the link only, no -r), then either "
            "`cp -al <main-checkout>/<dir>/node_modules <dir>/node_modules` (a hardlinked copy, what "
            "scripts/dev-box/worktree_env_link.sh now makes) or run the install into the empty directory.",
        )
    elif prog == "npm" and (args[:1] in (["test"], ["t"]) or args[:2] == ["run", "test"]):
        if _cwd_is(cwd, "e2e-tests"):
            raise Block(
                "e2e-npm-test",
                "never plain `npm test` in e2e-tests (the HTML reporter hangs); "
                "run `npx playwright test --reporter=dot`.",
            )
    elif prog == "gh" and args[:2] == ["pr", "merge"] and "--auto" in args and env.get("EDU_PR_LAND_HOOKS") != "0":
        raise Block(
            "gh-merge-auto",
            "arming auto-merge and ending the turn is how PRs got stranded red or conflicting "
            "(2026-10-28-agents-land-their-prs). Run `scripts/pr_land.py <pr>` with run_in_background "
            "instead: it arms auto-merge once the head's checks exist and wakes you on red, conflict or merge.",
        )
    elif prog == "gh" and args[:2] == ["auth", "refresh"] and "workflow" in " ".join(args):
        raise Block(
            "gh-workflow-scope",
            "`gh auth refresh -s workflow` is a no-op for this token-authenticated gh. "
            "Commit the workflow change and hand the branch to the owner.",
        )
    elif prog in ("env_decrypt.sh", "env_encrypt.sh") and env.get("EDU_DEV_BOX") == "1":
        raise Block("dev-box-secrets", "the age key is deliberately absent on the dev box; say which key is missing instead.")
    elif re.fullmatch(r"seed_prod\.py|seed_e2e_\w*\.py", prog) or (
        prog.startswith("python") and args and re.search(r"(^|/)(seed_prod|seed_e2e_\w*)\.py$", args[0])
    ):
        if "-h" in tokens or "--help" in tokens:
            raise Block("seed-help", "these seed scripts write to the shared dev DB BEFORE argparse runs; read the source instead of --help.")


#: Programs whose output is a PID list. A `kill $var` in a command that also
#: runs one of them is a computed kill, however the list reached the variable
#: (`pids=$(…)`, `for p in $(…)`, `read`).
PID_LISTERS = {"ps", "pgrep", "pidof", "lsof", "fuser", "ss", "netstat", "pstree"}
SHELL_KEYWORDS = {"do", "then", "else", "elif", "{", "!", "if", "while", "until"}


def _expanded_segments(command: str, depth: int = 0, mask: bool = False) -> list[list[str]]:
    """Every simple command, including the scripts of `bash -c '…'` / `eval`,
    so wrapping a kill or an rm in a second shell does not hide it from the guard.

    With ``mask``, every `$` the shell will not expand (single-quoted, escaped)
    becomes LITERAL_DOLLAR; a nested script is unmasked before it is parsed
    again, because the inner shell does expand it."""
    text = _strip_heredocs(command, ANY_HEREDOC)
    if mask:
        text = _mask_literal_dollars(_strip_comments(text.replace("\\\n", " ")))
    out: list[list[str]] = []
    for item in _segments(text):
        if item in ("(", ")"):
            continue
        out.append(item)
        if depth >= 3:
            continue
        tokens = _command_tokens(item)
        inners: list[str] = []
        if tokens[:1] == ["eval"]:
            inners.append(" ".join(tokens[1:]))
        else:
            for i, t in enumerate(tokens):
                if os.path.basename(t) not in SHELLS:
                    continue
                for j in range(i + 1, len(tokens)):
                    if not tokens[j].startswith("-"):
                        break
                    if re.fullmatch(r"-[A-Za-z]*c[A-Za-z]*", tokens[j]) and j + 1 < len(tokens):
                        inners.append(tokens[j + 1])
                        break
        for inner in inners:
            if mask:
                inner = _unmask(inner)
                if tokens[:1] == ["find"]:
                    # `find -exec sh -c 'rm "$1"' _ {}`: a positional is the found path, never empty.
                    inner = FIND_POSITIONAL.sub("found", inner)
            out += _expanded_segments(inner, depth + 1, mask)
    return out


def _command_tokens(item: list[str]) -> list[str]:
    """The program and its arguments: assignments, wrappers and the shell
    keyword that opens a loop body or a branch (`do rm …`) stripped."""
    tokens = _strip_prefix(item)
    while tokens and tokens[0] in SHELL_KEYWORDS:
        tokens = _strip_prefix(tokens[1:])
    return tokens


def check_kill_context(command: str) -> None:
    """A `kill` of a variable that holds a computed PID list (see PID_LISTERS)."""
    segments = _expanded_segments(command)
    progs = set()
    subst_vars = set()
    for item in segments:
        tokens = _strip_prefix(item)
        if tokens:
            progs.add(os.path.basename(tokens[0]))
        for t in item:
            m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", t)
            if m and (m.group(2).endswith("$") or "$(" in m.group(2) or "`" in m.group(2)):
                subst_vars.add(m.group(1))
    listing = bool(progs & PID_LISTERS)
    for item in segments:
        # `for … do kill $p`, `if …; then kill …`: the keyword starts the segment.
        tokens = _command_tokens(item)
        if not tokens:
            continue
        prog = os.path.basename(tokens[0])
        if prog == "xargs" and any(os.path.basename(a) == "kill" for a in tokens[1:]):
            raise Block("computed-kill", COMPUTED_KILL_HOW)
        if prog != "kill":
            continue
        check_kill(tokens[1:])
        for a in tokens[1:]:
            m = re.fullmatch(r"-?\$\{?([A-Za-z_][A-Za-z0-9_]*|!)\}?", a)
            if m and m.group(1) != "!" and (listing or m.group(1) in subst_vars):
                raise Block("computed-kill", COMPUTED_KILL_HOW)


RM_VARIABLE_PATH_HOW = (
    "a delete path built from a variable deletes its parent when the variable is empty, and "
    "Claude Code stops for the owner's approval on such a call (a lane ran `rm -rf $S/html` "
    "26 times on 2026-10-15). Write each variable in the path as \"${VAR:?}\" "
    "(`rm -rf \"${S:?}/html\"`), or use a literal path."
)
RM_SUBSTITUTION_HOW = (
    "a delete path from a command substitution is empty when the command prints nothing. "
    "Assign it first and guard the variable: `f=$(mktemp) && rm -f \"${f:?}\"`."
)

#: `${NAME:?…}` aborts the command when NAME is empty or unset (positional too).
GUARDED_EXPANSION = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*|[0-9]+):\?[^}]*\}")
#: Stand-ins for characters the shell takes literally (quoted or escaped): a
#: `$` it will not expand, and the metacharacters the tokenizer would otherwise
#: read as a redirection, a subshell or a command separator.
MASKS = {"$": "\x00", "<": "\x01", ">": "\x02", "(": "\x03", ")": "\x04", ";": "\x05", "&": "\x06", "|": "\x07"}
LITERAL_DOLLAR = MASKS["$"]
#: Positional parameters, which `find -exec sh -c` sets to the found paths.
FIND_POSITIONAL = re.compile(r"\$(?:[0-9@*]|\{[0-9@*]\})")


def _unmask(text: str, keep_dollar: bool = False) -> str:
    for ch, m in MASKS.items():
        if not (keep_dollar and ch == "$"):
            text = text.replace(m, ch)
    return text


def _mask_literal_dollars(command: str) -> str:
    """Replace each character in MASKS that the shell takes literally with its stand-in:
    everything inside single quotes, the escaped character after a backslash, and
    inside double quotes every metacharacter but `$` (which double quotes expand)."""
    out: list[str] = []
    quote = None
    i = 0
    while i < len(command):
        c = command[i]
        if quote == "'":
            out.append(MASKS.get(c, c))
            if c == "'":
                quote = None
        elif c == "\\" and i + 1 < len(command):
            nxt = command[i + 1]
            out.append(MASKS[nxt] if nxt in MASKS else c + nxt)
            i += 1
        else:
            if c == '"':
                quote = None if quote == '"' else '"'
            elif c == "'" and quote is None:
                quote = "'"
            elif quote == '"' and c in MASKS and c != "$":
                c = MASKS[c]
            out.append(c)
        i += 1
    return "".join(out)


#: Special parameters that are never empty: the shell's PID, status, counts, flags.
NEVER_EMPTY = re.compile(r"\$[$?#-]")
#: A redirection token (`>`, `2>>`, `&>`, `<`), alone or glued to its target.
REDIRECTION = re.compile(r"^(?:[0-9]*|&)[<>]+&?")
#: Options `find` takes before its start paths; `-D` and `-O` may take an argument.
FIND_LEADING = re.compile(r"^(?:-(?:[HLP]+|O[0-9]*|D)|--)$")


def _drop_redirections(args: list[str]) -> list[str]:
    """The arguments with redirections (`>log`, `2>&1`, `&>/dev/null`, a bare `>`
    and its target) dropped: the paths of a delete, the words of a git command."""
    out: list[str] = []
    skip = False
    for a in args:
        if skip:
            skip = False
            continue
        m = REDIRECTION.match(a)
        if m:
            skip = m.end() == len(a)
            continue
        out.append(a)
    return out


def _check_delete_operand(a: str) -> None:
    a = NEVER_EMPTY.sub("", _unmask(a, keep_dollar=True))
    # The tokenizer splits on parentheses, so `$(cmd)` and `$((n))` arrive as a trailing `$`.
    if a.endswith("$") or "$(" in a or "`" in a:
        raise Block("rm-variable-path", RM_SUBSTITUTION_HOW)
    if "$" in GUARDED_EXPANSION.sub("", a):
        raise Block("rm-variable-path", RM_VARIABLE_PATH_HOW)


def _find_deletes(args: list[str]) -> bool:
    for k, a in enumerate(args):
        if a == "-delete":
            return True
        if (a in ("-exec", "-execdir", "-ok", "-okdir") and k + 1 < len(args)
                and os.path.basename(args[k + 1]) == "rm"):
            return True
    return False


def check_delete_context(command: str) -> None:
    """Every variable in an `rm` operand (direct or under `xargs`), or in the
    start path of a deleting `find`, must be `${VAR:?}`-guarded."""
    for item in _expanded_segments(command, mask=True):
        tokens = _command_tokens(item)
        if not tokens:
            continue
        prog = os.path.basename(tokens[0])
        args = tokens[1:]
        if prog == "xargs":
            rm_at = next((k for k, a in enumerate(args) if os.path.basename(a) == "rm"), None)
            if rm_at is None:
                continue
            prog, args = "rm", args[rm_at + 1:]
        if prog == "rm":
            for a in _drop_redirections(args):
                _check_delete_operand(a)
        elif prog == "find" and _find_deletes(args):
            k = 0
            while k < len(args) and FIND_LEADING.match(args[k]):
                k += 2 if args[k] in ("-D",) else 1
            for a in args[k:]:
                if a.startswith("-") or a in ("(", "!", MASKS["("]):
                    break
                _check_delete_operand(a)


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


#: Words that open a compound command before the real program (`then cat > f`).
_COMPOUND_OPENERS = {"then", "do", "else", "{", "!", "("}
#: A stdout redirection token, joined (`>f`, `>>f`, `&>f`, `1>f`) or bare (`>`).
_STDOUT_REDIRECT = re.compile(r"^(?:1|&)?>>?\|?(.*)$")
#: The programs that only copy their stdin: a heredoc fed to one of them IS the
#: file's content (`cat > f <<EOF`), unlike one fed to node / python / git / gh.
_STDIN_COPIERS = {"cat", "tee"}
_HEREDOC_WRITE_HOW = (
    "Claude Code cannot statically parse a heredoc copied into a file, so it stops for the owner's "
    "manual approval (\"Dangerous rm operation not ruled out\"). Create or overwrite the file with the "
    "Write (or Edit) tool, then run any command on it in its own plain Bash call."
)


def _program(tokens: list[str]) -> tuple[str, list[str]]:
    """The command word of a segment and its arguments, past compound openers,
    assignments and wrappers (`then sudo -u x tee -a f` -> tee, [-a, f])."""
    words = list(tokens)
    while words and words[0] in _COMPOUND_OPENERS:
        words = words[1:]
    words = _strip_prefix(words)
    if not words:
        return "", []
    head = words[0].split("<<", 1)[0]  # `cat<<EOF` glues the operator to the word
    return os.path.basename(head), words[1:]


def _is_file(target: str) -> bool:
    return bool(target) and not target.startswith("&") and not target.startswith("/dev/")


def _redirects_stdout_to_a_file(args: list[str]) -> bool:
    for i, tok in enumerate(args):
        tok = tok.split("<<", 1)[0]  # `>f<<'EOF'`
        m = _STDOUT_REDIRECT.match(tok)
        if not m:
            continue
        target = m.group(1) or (args[i + 1].split("<<", 1)[0] if i + 1 < len(args) else "")
        if _is_file(target):
            return True
    return False


def _tees_to_a_file(args: list[str]) -> bool:
    operands = [t for t in args if not t.startswith("-") and "<<" not in t and not _STDOUT_REDIRECT.match(t)]
    return any(_is_file(t) for t in operands)


def _has_heredoc(tokens: list[str]) -> bool:
    return any("<<" in t and "<<<" not in t for t in tokens)


def check_heredoc_writes(command: str) -> None:
    """A heredoc copied into a file — fed to `cat` / `tee` whose output is a
    file (`cat > f <<'EOF'`, `cat <<'EOF' | tee f`, `tee f <<'EOF'`) — stops
    Claude Code's own command parser for a manual approval in agent sessions
    (2026-11-06). A heredoc fed to any other program (`git commit -F -`,
    `python3 -`, `node - … | tee log`) is untouched; so are a brace group or
    subshell redirected as a whole and a command shlex cannot parse."""
    try:
        segments = _segments_with_seps(_strip_heredocs(command, ANY_HEREDOC))
    except ValueError:
        return
    pipeline: list[list[str]] = []
    for sep, item in segments + [("", [])]:
        if sep not in PIPES and pipeline:
            _check_pipeline(pipeline)
            pipeline = []
        if isinstance(item, list) and item:
            pipeline.append(item)


def _check_pipeline(pipeline: list[list[str]]) -> None:
    for k, stage in enumerate(pipeline):
        if not _has_heredoc(stage):
            continue
        prog, args = _program(stage)
        if prog not in _STDIN_COPIERS:
            continue
        writes = _redirects_stdout_to_a_file(args) or (prog == "tee" and _tees_to_a_file(args))
        if not writes and prog == "cat":
            # `cat <<'EOF' | tee f`: the copy goes on to a tee that writes it.
            for later in pipeline[k + 1:]:
                nprog, nargs = _program(later)
                if nprog != "tee":
                    break
                if _tees_to_a_file(nargs) or _redirects_stdout_to_a_file(nargs):
                    writes = True
                    break
        if writes:
            raise Block("heredoc-file-write", f"a heredoc copied into a file ({prog} … <<EOF). {_HEREDOC_WRITE_HOW}")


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
