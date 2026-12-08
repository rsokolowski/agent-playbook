<!-- EXCERPT: source `automation/content-agent/README.md` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). Kept: the introduction (lines 1-12) and the section "Two users" (lines 30-175). Cut: files table, daily run, file contract, knobs, setup, failure modes. Hostnames, internal paths and logins redacted. -->

# Content agent — runner runbook

The unattended runner that writes Umiesz's Poradnik guides and Nowości posts
for the owner to approve. Design:
`docs/superpowers/specs/2026-10-29-content-agent-design.md` (§5 the daily
loop, §8.6 runner, §9 security). Operating procedure of the sessions:
`.claude/skills/content-agent/SKILL.md`.

It runs in its own Incus container on the home server (`content-agent`, spec D17),
once a day at 05:30 Europe/Warsaw. It never publishes: everything it writes
lands as an idea or a draft in the admin panel (`/admin/content`), and the
owner's approval is the only way onto the public site.

[... cut: the files table ...]

## Two users

The sessions browse the open web, so assume one can be steered by a page
(spec §9.3). Inside the container:

| | `agent` (the runner) | `ca-session` (sessions and session-written code) |
|---|---|---|
| holds | `~/content-agent/agent.env` (API token, ElevenLabs, GPU, ClickHouse), `~/.claude_auth`, the deploy key | the Claude token of the run (passed per session), its own Postgres role `ca_session` (CREATEDB) |
| runs | `run_once.sh`, `bundle.py`, `content_api.py`, `schemas.py`, `linkcheck.py`, `narrate.py` — only from its trusted clone `~/content-agent/work` | `claude -p` sessions (cwd: the session clone `~ca-session/repo`), `instance.sh`, `record.js` + `capture.js`, `make_clip.py` (the runner's copy, ffmpeg on session-made media) |
| home | 0700 | 0750, `agent` not in its group |

The runner reaches the session user only through
`sudo -n -u ca-session --preserve-env=<names> /usr/local/lib/content-agent/session-exec <kind>`;
sudoers allows exactly that command with `env_keep` limited to `CA_HOME CA_REPO
CA_PATH CA_TIMEOUT CA_USER CA_MIRROR LANG LC_ALL TERM CLAUDE_CODE_OAUTH_TOKEN
CLAUDE_CONFIG_DIR PLAYWRIGHT_MCP_OUTPUT_DIR` (a test ties this list to the
names the runner sends). No API token, ElevenLabs, GPU or ClickHouse
credential ever crosses; `install.sh` refuses any other sudo grant.

Every command's time limit (`CA_TIMEOUT`) is enforced inside `session-exec`,
as `ca-session`, so the signal reaches the session and its children; the
runner's own `timeout` (two minutes longer) can only reach sudo. After every
command it runs as `ca-session` (except `instance up`, whose instance the
recording still needs), before every session and before the sync, the
runner calls `session-exec reap`: `kill -KILL -1` as `ca-session`, which
reaches that user's processes and nothing else (it refuses to run as root, as
the sudo caller, or as anyone but `CA_USER`). A reap that fails stops the
run's sessions, and the track it followed is not posted. Sessions run one at a time, so nothing a
session started (a server, a browser, a watcher on the shared files) is
alive when the next one, above all a reviewer, starts.

What a session leaves **on disk** is handled the same way: a steered session
must not plant instructions, settings, hooks, skills, MCP servers or code that
a later session loads.

- **Per run** (`session-exec sync-repo`): the home is emptied, then the run's
  dependencies are built in `~ca-session/deps` from the lockfiles of a
  throwaway clone of the mirror: `frontend/` and `e2e-tests/` `npm ci`
  (checked against `package-lock.json`) and a new `backend/venv`
  (`pip install --no-cache-dir`). Nothing of an earlier run is reused.
- **Per command**: every `claude` session and every `instance` and `record`
  command runs in its own full clone of the mirror (full history: the
  sessions look facts up at prod's `deployed_sha` and at older clip SHAs;
  `--no-local`, no template hooks, no alternates), made at `~ca-session/repo` just before
  it and deleted by its exact path after it; `frontend/node_modules`,
  `e2e-tests/node_modules` and `backend/venv` in it are symlinks into
  `~/deps`. A file one session plants in its clone is gone for the next.
- **Per session**: before every `claude` session `~ca-session` is cut back
  to `~/deps`. Everything else in the home is deleted, whatever its name —
  `CLAUDE.md`, `.claude/`, caches (the npm and `npx` cache of the Playwright
  MCP), the instance state of `~/content-agent/`, `~/tmp` (every command's
  `TMPDIR`); the walk uses `find -P`,
  so a symlink is deleted as a link and never followed, and opens every
  directory top-down first, so one a session made unreadable (`chmod 000`)
  is deleted too. `ca-session`'s entries in `/tmp`, `/var/tmp` and `/dev/shm`
  go the same way. Every `.claude/`,
  `CLAUDE.md`, `CLAUDE.local.md`, `.mcp.json` and `.claude.json` is deleted
  from the session's `--add-dir` (the run's scratch dir) and from `~/deps`
  (symlinked into every clone), so an author cannot leave a skill there for
  its reviewer; that walk too opens every directory first, and a `find`
  that still fails stops the session instead of skipping what it could
  not read. `CLAUDE_CONFIG_DIR` is a new empty
  directory the runner makes under `<content-agent-shared-dir>/claude-config/`
  (mktemp, 2770); `session-exec` removes it when the session ends, the runner
  again after, and the 14-day prune catches one a killed session left. The
  Claude token still comes from the environment. Sessions run with
  `--setting-sources project --strict-mcp-config`: only the clone's tracked
  settings and the runner's `mcp.json`.
- **Nothing runs between sessions**: `cron`, `at` and systemd user timers
  would run `ca-session`'s code after the reap and outside every reset (a
  crontab lives in `/var/spool/cron`, not in the home). `provision_container.sh`
  writes `/etc/cron.allow` listing only `agent`, puts `ca-session` in
  `/etc/at.deny` (and `/etc/at.allow` lists only `agent` when `at` is
  installed), removes its crontab and at jobs, switches its lingering off and
  fails unless `crontab -l` as `ca-session` is refused; `install.sh` warns
  when any of that is missing. Without lingering or a login session
  `ca-session` has no systemd user manager, so `systemctl --user` and
  `systemd-run --user` have nothing to run in. The polkit policy Ubuntu ships (checked on 20.04) lets a user
  switch lingering on for itself, so before every session `session-exec`
  switches it off again and stops when it cannot, and it also stops when
  `ca-session` has a crontab or an at job. Once provisioning has written
  `cron.allow` / `at.deny`, `crontab -l` and `atq` are refused to
  `ca-session`, so that check can no longer fire: it guards a container that
  has not been re-provisioned yet. If `at` is installed later, keep the
  provisioned `/etc/at.deny` (`apt-get -o Dpkg::Options::=--force-confold`).
- **Never sourced**: the Postgres login is the root-owned
  `/etc/content-agent/pg.env`, parsed line by line (below); `session-exec`
  sets its own environment again after reading it. Before every command that
  gets that login it resets what the role `ca_session` may set on itself
  and keeps across connections: `ALTER ROLE ca_session RESET ALL` (also per
  database) and `ALTER DATABASE … RESET ALL` on the databases it owns. Those
  databases themselves persist (a scratch DB a session made); nothing reads
  one except by name, and the recording instance's `ca_walk_<name>` is
  dropped and created afresh by `instance.sh up`.
- **Root-owned, outside the home**: what the sessions execute that is not in
  the clone or `~/deps` — the `claude` CLI (`/usr/local/bin/claude`) and
  Playwright's Chromium (`/opt/ms-playwright`, `PLAYWRIGHT_BROWSERS_PATH`),
  both installed as root by `provision_container.sh` — and every directory
  of the session `PATH` (`CONTENT_AGENT_SESSION_PATH`,
  `/usr/local/bin:/usr/bin:/bin`; `session-exec` refuses an entry that is
  missing, that user can write, whose parent it can write, or that lies in
  its home). `PYTHONNOUSERSITE=1`, an empty
  `NODE_OPTIONS`, `GIT_CONFIG_GLOBAL` pointing at the root-owned
  `/etc/content-agent/gitconfig` (only the runner's mirror named a safe
  directory, hooks and fsmonitor off), `GIT_CONFIG_NOSYSTEM=1` and
  `GIT_NO_REPLACE_OBJECTS=1` keep that user's site-packages, node options,
  git config and replace refs out of every process; `DISABLE_AUTOUPDATER=1`
  keeps the CLI from updating itself into its home. A Playwright bump on main
  needs a re-run of `provision_container.sh` (the browser revision follows
  `e2e-tests/package-lock.json`).

Measured on the WSL desktop (2026-10-29): a full clone 31 s (2.6 GB), made
for every session and for `instance up`; `npm ci` of `frontend/` 13 s and
`e2e-tests/` 1 s, a venv with `pip --no-cache-dir` 34 s: a sync of about a
minute, far inside `CONTENT_AGENT_SYNC_TIMEOUT`, which `session-exec`
enforces on each of the sync's steps itself.

**Residual risk.** All sessions run as one uid. Within one run, `~/deps`
(`node_modules`, the venv) is writable by every session of the run and is
symlinked into every later session's clone, so a steered author can change
a dependency that later code of the same run loads: a command the
**reviewer** runs through it (`backend/venv/bin/python`, `npx` in
`frontend/`), the rehearsal instance, the recording. The CLI files are
scrubbed from `~/deps` before every session, but code in it is not checked;
the next run rebuilds it. A
session cannot reach the runner's secrets, post anything, or change what
the runner executes; the owner, who reads every draft before anything is
public, remains the last gate.

Shared, group `ca-share`, under `<content-agent-shared-dir>/`: `mirror.git` (the
runner pushes its clone there, the session clone fetches from it — the runner
never runs git in a tree the sessions can write) and `scratch/<run-id>.XXXXXX/`
(`scratch/` and each run dir are 3770: setgid, sticky, so `ca-session` can
neither predict the name nor rename what the runner put there; the runner
creates the run dir with `mktemp -d` and fills it while it is still 0700;
`bundle/` is a read-only copy, the sessions write `out/`). Everything the runner reads from `out/` — JSON, media, even
the notes it copies into its log (`content_api.py cat-session`) — is opened
relative to a directory fd walked from `/` with `O_NOFOLLOW` at every
component, as a regular file (`fstat`), size-capped, media checked by magic
bytes; everything it writes or removes there goes through the same pinned
fd, a fresh `O_EXCL` temp file and a rename, and only under
`CONTENT_AGENT_SHARED_DIR`.

The runner's own half of each run lives in `~/content-agent/runs/<run-id>/`
(the bundle original it validates against, the plan, the review rounds,
the clip work dir, the run summary).
