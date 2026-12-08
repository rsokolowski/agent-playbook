#!/usr/bin/env bash
# EXCERPT: source `deploy/prod_autopromote.sh` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). Kept: the header comment (lines 1-78). Cut: the implementation. Hostnames, internal paths and logins redacted.
#
# prod_autopromote.sh — promote the newest green, QA-approved, smoke-tested bake
# to PRODUCTION.
#
# Runs ON THE PROD HOST (the GCE VM <prod-vm> since 2026-08-18; a home server before),
# unattended, from cron every 15 minutes, offset from the staging autodeploy so
# the two never contend for docker/gh at the same minute:
#
#   7,22,37,52 * * * * flock -n <stack-dir>/.autopromote.lock \
#                        <stack-dir>/src/deploy/prod_autopromote.sh
#
# It is the unattended twin of `make deploy-latest` (deploy/deploy.sh --latest),
# with the same commit selection (newest successful bake.yml run on main that is
# still an ancestor of origin/main), the same TWO promotion gates (deploy/
# qa_gate.py against staging's qa_items rows — "did a reviewer look at it"; and
# deploy/smoke_gate.py against staging's smoke_runs rows — "does it actually
# work", docs/superpowers/specs/2026-08-29-staging-smoke-gate-design.md) and the
# same downgrade guard —
# except it pulls on the prod host instead of being pushed from the dev machine, and
# it never has an operator to answer a prompt, so every ambiguous situation
# resolves conservatively.
#
# Quiet when there is nothing to do: an up-to-date prod, or a newest green bake
# whose QA items are still PENDING, or one whose staging smoke run has not
# happened yet, logs one line and exits 0. Waiting for QA is the normal state of
# this system, not an incident, and neither is waiting a few minutes for the
# smoke run of a build that landed on staging one tick ago. Neither is a one-off network
# hiccup: `git fetch` is retried with backoff (fetch_with_retry) before it is
# allowed to alert.
#
# Fail-closed rules (both deliberate):
#
#   * Staging's database unreachable ⇒ die. BOTH gates' verdicts live there; an
#     unreadable table is "unknown", not "approved", and unattended promotion on
#     an unknown gate is exactly the failure this whole mechanism exists to
#     prevent. The same applies to a SMOKE_ROWS_CMD the VM has not been given
#     yet: the promoter alerts once and ships nothing until an operator adds the
#     override (docs/DEPLOYMENT.md). `SMOKE_GATE_IGNORE=1` in autopromote.env is
#     the deliberate, logged way out.
#
#   * A failed apply.sh does NOT strip GIT_SHA from prod.env — the deliberate
#     ASYMMETRY with deploy/staging_autodeploy.sh, which does strip it. On
#     staging, a stale stamp wedges the stack on old containers with no operator
#     watching, and staging's data is disposable, so retrying the same candidate
#     forever is the safe direction. On production the stamp reflects a system
#     that is serving families and has pre-migration backups: after a half-
#     applied deploy the safest thing this script can do is STOP. So it leaves
#     the stamp (which describes what apply.sh last intended to run), alerts
#     once, and does not retry that candidate on the next tick — a human reads
#     the log, fixes prod, and either re-runs `make deploy` or lets the next
#     green+approved bake move things forward. Wedging on stale is a bad day on
#     staging and the correct default on prod.
#
# After a SUCCESSFUL apply it runs `deploy/prod_smoke.sh` — the post-promote
# smoke, ALERT-ONLY (2026-09-21, ledger D36). It never gates, never rolls back
# and never changes this script's exit status: a red prod smoke is a Telegram
# line plus one `type:ci status:agent env:prod` issue, and the next promotion
# goes ahead regardless. A VM that has not been provisioned for it yet (exit 3)
# gets ONE alert per sha and is then silent. `PROD_SMOKE_IGNORE=1` in
# autopromote.env turns it off, loudly. See docs/DEPLOYMENT.md → "Prod
# post-promote smoke".
#
# Off switch: `touch $PROD_STACK/.autopromote-paused` makes every run exit
# quietly. Required before any deliberate move to a commit that is NOT the
# newest approved one (a `--sha` rollback, a `--skip-qa-gate` ship of an older
# tree) — prod then looks merely "behind" and would be promoted straight back.
#
# Telegram: failures are de-duplicated by <candidate sha, step> through
# .autopromote-last-alert (a stuck state must not become 96 messages a day);
# successful promotions always announce. A prod.env whose GIT_SHA disagrees with
# LAST_GOOD_SHA — the fingerprint of a deploy that died half-way — gets its own
# once-per-disagreement warning through .autopromote-last-stale-alert, so the
# "Up to date" that follows a failed apply cannot pass for health. Credentials come from prod.env, read in
# a subshell so the bot token never enters apply.sh's environment.
#
# Operator runbook: docs/DEPLOYMENT.md ("Automatic promotion"), install:
# docs/STAGING.md.

# [... lines 79-1015 cut: the implementation ...]
