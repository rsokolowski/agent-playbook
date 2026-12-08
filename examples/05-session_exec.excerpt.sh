#!/usr/bin/env bash
# EXCERPT: source `automation/content-agent/session_exec.sh` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). 487 lines. Kept: the header, the PATH checks and the reap command. Cut: the reset walk and the other commands (marked). Hostnames, internal paths and logins redacted.
#
# session_exec.sh — the only command the runner (user `agent`) may run as the
# session user (`ca-session`). Installed root-owned by provision_container.sh
# as /usr/local/lib/content-agent/session-exec and named in the sudoers rule:
#
#   agent ALL=(ca-session) NOPASSWD: /usr/local/lib/content-agent/session-exec
#
# so everything that browses the web or runs session-written code runs as a
# user that can read neither the runner's secrets (~agent is 0700) nor the
# code the runner executes (its own clone, in that home). The runner calls:
#
#   session-exec sync-repo                       once per run: the run's dependencies (~/deps)
#   session-exec claude <claude -p args...>      one LLM session, cwd a fresh session clone
#   session-exec instance up|down <name> [...]   video/instance.sh of a fresh session clone
#   session-exec record <track dir> <name>       node video/record.js capture.js (session-written)
#   session-exec make-clip <work dir>            python3 <work dir>/make_clip.py build . (the
#                                                runner's copy; ffmpeg on session-made media)
#   session-exec reap                            SIGKILL every process of this user
#
# Environment (preserved by sudo, set by the runner; sudo's env_keep lists the
# same names): CA_HOME this user's home, CA_REPO the session clone (directly in
# CA_HOME), CA_PATH (root-owned directories only: an entry this user can write,
# or one under its home, is refused), CA_TIMEOUT the wall clock of the command
# in seconds, CA_USER the session user the runner is configured for (reap
# checks it), CA_MIRROR (sync-repo, claude, instance, record),
# CLAUDE_CODE_OAUTH_TOKEN / CLAUDE_CONFIG_DIR / PLAYWRIGHT_MCP_OUTPUT_DIR
# (claude). Nothing else crosses. The Postgres login for the scratch DBs is
# this user's own (role ca_session, CREATEDB only), parsed from the root-owned
# /etc/content-agent/pg.env (0640 root:ca-session) that provision_container.sh
# writes; the session gets it too, for the rehearsal instance its author runs.
#
# The timeout runs here, as this user: the runner's own `timeout` can signal
# sudo but not the processes behind it. What a session leaves running after it
# (a background server, a browser, a watcher on the shared files) ends with
# `reap`, which the runner calls after every command it runs here and before
# every reviewer: sessions run one at a time, so between them nothing of this
# user may be alive.
#
# What a session leaves on disk is the other half (README → "Two users"):
#   - every claude, instance and record command runs in a fresh clone of the
#     mirror made just before it at CA_REPO and deleted after it; the run's
#     dependencies (node_modules, the venv) are installed once per run, by
#     sync-repo, into ~/deps and symlinked into each clone;
#   - before every session and every sync-repo this user's home is cut back to
#     ~/deps (sync-repo: to nothing), walking with find -P: a symlink is
#     deleted as a link, never followed; its entries in /tmp, /var/tmp and
#     /dev/shm go too (TMPDIR is ~/tmp), and a crontab, an at job or lingering
#     (a systemd user manager running between sessions) stops every session;
#   - each session gets a fresh CLAUDE_CONFIG_DIR, removed when it ends, and its
#     --add-dir directories and ~/deps lose every file the CLI would load from them;
#   - the Postgres role's own settings (ALTER ROLE / ALTER DATABASE ... SET) are
#     reset before every command that gets its login;
#   - no file this user can write is sourced: pg.env is root-owned and parsed;
#   - the CLI, git, python, node and the Playwright browsers run from root-owned
#     directories, with this user's site-packages, NODE_OPTIONS, git config and
#     git replace refs switched off.
#
# Changes to this file reach the container only by re-running
# provision_container.sh (it is a root-owned copy, on purpose).
set -euo pipefail
umask 0002          # the runner (group ca-share) reads and prunes what the sessions write
# sudo keeps the caller's working directory (the runner's 0700 home, or /root
# while provisioning); this user cannot enter it, and find fails when it
# cannot return there.
cd /

: "${CA_HOME:?CA_HOME not set}" "${CA_REPO:?CA_REPO not set}"
CA_HOME="${CA_HOME%/}"
CA_REPO="${CA_REPO%/}"
if [[ "${CA_HOME}" != /* || "$(dirname "${CA_REPO}")" != "${CA_HOME}" || "$(basename "${CA_REPO}")" == deps ]]; then
    echo "session-exec: CA_REPO must be a directory directly in CA_HOME (and not deps)" >&2
    exit 64
fi
DEPS="${CA_HOME}/deps"
# The Postgres login: root-owned, never sourced. CA_PG_ENV is not in sudo's
# env_keep, so under sudo it is always this path (the tests run without sudo).
PG_ENV_FILE="${CA_PG_ENV:-/etc/content-agent/pg.env}"
# Its git config, root-owned (provision_container.sh); CA_GITCONFIG likewise only
# outside sudo.
GIT_CONFIG_FILE="${CA_GITCONFIG:-/etc/content-agent/gitconfig}"
# Only directories this user cannot write: a binary it could replace would run
# in every later session.
CA_PATH="${CA_PATH:-/usr/local/bin:/usr/bin:/bin}"
IFS=: read -ra _path_dirs <<<"${CA_PATH}"
for _d in "${_path_dirs[@]}"; do
    # A missing entry, or one whose parent this user can write, it could create or
    # replace later.
    if [[ "${_d}" != /* || ! -d "${_d}" || -w "${_d}" || -w "$(dirname "${_d}")" || "${_d}/" == "${CA_HOME}/"* ]]; then
        echo "session-exec: CA_PATH entry '${_d}' is relative, missing, writable by $(id -un) (or its parent is) or in its home" >&2
        exit 64
    fi
done

# [... lines 94-469 cut: environment hardening, the home reset walk, the per-kind commands ...]

    reap)
        # Only ever as the session user: kill -1 reaches every process the caller may
        # signal, which for this user is its own and nothing else (not the runner's
        # sudo, not root's). Run as anyone else it would be a disaster, so refuse:
        # as root, as the user sudo was called by, and as anyone but the session
        # user the runner is configured for.
        if ! is_session_user; then
            echo "session-exec: reap runs only as the configured session user under sudo (this is $(id -un))" >&2
            exit 64
        fi
        kill -KILL -1 2>/dev/null || true
        exit 0
        ;;

# [... lines 483-487 cut: end of dispatch ...]
