<!-- EXCERPT: source `docs/EXTERNAL_CODING_MODELS_EVALUATION_2026-09.md` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). 526 lines. Kept: method, code-task results, merge review, reviewer test, operations, verdicts, the walker test, the glm-5.4 harness traps and verdict, the Opus comparison method and verdict. Cut: detail tables and side findings (marked); one line on how the Opus runs were scheduled removed. Hostnames, internal paths and logins redacted. -->

# External coding models, measured on this repo — GLM-5.3-flash, 2026-09-18

**GLM-5.4 was run through arms A, B and C on 2026-11-23: see section H.** Opus 5.5 on the same tasks,
judged blind by Opus 5.5 and Fable 5.2, is section I. Sections A–G are the September measurement of
GLM-5.3-flash.

**Status: measured evidence behind the GLM lanes.** GLM has since become the default implementer for
specified work (`2026-09-18-glm-default-implementer`), and the caller picks its model per task from these
measurements (`2026-11-23-glm-model-per-task`, delegate-to-glm skill). This doc records what was measured so the next person asking „could a cheaper model do
this work?" reads the numbers instead of re-running the experiment. Companion verdicts for the other two
candidates: `archive/LOCAL_LLM_QWEN.md` (local Qwen3.8-27B) and the Muse CLI run referenced below.

Third replication of the 2026-09-14/15 Qwen3.8-27B spike and the 2026-09-15 Muse CLI spike: same 7 task
sandboxes rebuilt at the same pre-fix commits, same briefs, same hidden-test bar, same authoring pools,
same blind-grading protocol, same reviewer experiment (literally the same 88 texts and Opus verdicts).
Graders: Opus (blind). Owner rulings: phases 1–3 only, flash primary with glm-5.3 re-runs on failures,
real repo content (paid z.ai sub accepted as the data-handling basis).

References: `<scratch-dir>/offload-spike-20260914/scratch/FINDINGS.md` (qwen),
`<scratch-dir>/muse-spike-20260915/report/FINDINGS.md` (muse).

**The structural difference from both earlier spikes: GLM ran inside Claude Code itself** — the same
harness, tools, system prompt and agent loop Opus uses. Qwen had Qwen Code, muse had the muse CLI, and
the qwen spike explicitly dropped its Claude-Code harness test. This run therefore isolates the *model*
rather than model+harness, and removes the biggest caveat the earlier two carried.

Invocation (`glm.sh`): env-only, never the shared settings file — `CLAUDE_CONFIG_DIR=/tmp/glm-cfg/<uniq>`,
`ANTHROPIC_BASE_URL=https://api.z.ai/api/anthropic`, `ANTHROPIC_AUTH_TOKEN=$(cat <zai-key-file>)`,
all three tier vars pinned to `glm-5.3-flash`, `claude -p … --output-format stream-json --verbose
--permission-mode bypassPermissions`.

## A. Code tasks — 7 real repo tasks, scored in a full-repo worktree at the pre-fix commit

| # | task | wall | turns | GLM-flash result | muse | qwen |
|---|---|---|---|---|---|---|
| g1 | TapeDiagram from spec | 18.9 m | 23 | **34/34 incl. shipped-pools 7/7; tsc 0** | 750/750 | 5/7 shipped fail |
| g2 | #1258 login-link mint race | 5.0 m | 18 | **hidden 4/4; own 6/6 ×3; tsc 0** | same | own test flaky |
| g3 | #1257 letters in `answerType:int` | 33.4 m | 89 | **711/711 with hidden; own 169 ×3; tsc 0** | 725/725 | 725/725 |
| g5 | #1259 token refresh | 30.1 m | 48 | partial — **1** hidden failure | partial (2) | partial (2) |
| g6 | #1064 fraction partial-credit card | 12.7 m | 49 | **117/117; own 120 ×3** | 117/117 | 117/117 |
| g4 | #1273 ShapeSVG (~6K-line file) | 54.4 m | 128 | partial — 4 hidden failures | partial (3) | **failed twice** |
| g7 | #1169 backend rule 29 (Python) | 23.7 m | 102 | partial — 1 hidden failure, **naming only** | partial (2) | solved |

**Tally: 4 solved / 3 partial / 0 failures** — the same shape as muse (4/3/0), better than qwen (5/1/1)
on robustness, and every partial is stronger than the corresponding partial in the earlier runs.


[... cut: the three partial solutions in detail ...]

### Opus merge review of GLM's diffs (g2 + g3) — the "GLM drafts, Opus reviews" step
**153K subagent tokens for both (60.7K + 92.3K); muse's two diffs 94.9K, qwen's 72.7K; Opus solving
#1257 alone 127K.** GLM's diffs cost more to review because they carry more novel structure — the g3
reviewer scanned all 14,923 authored cases under `backend/content` on its own initiative.

- **g2 (#1258): MERGE.** Exactly recommendation A, module-level in-flight map, dedup survives the 401
  refresh replay (verified), covers the cross-remount case the per-instance ref cannot. Three minors:
  module state not reset between tests; the suite crashes rather than failing legibly when the fix is
  reverse-patched out; a Polish comment in a repo whose agent-written prose is English, plus one dead
  identity check.
- **g3 (#1257): MERGE, zero majors.** **The MAJOR defect muse produced on this exact task does not
  reproduce**: muse's digits-only fallback stripped comma/dot/minus/space for the ~2098 shipped cases
  with no `answerType`; GLM's per-shape routing is safe because units live in `answer_unit` and are
  rendered as a caption, never submitted (677 unit-carrying cases verified). Behaviourally it lands where
  the real PR #1260 landed. Five minors: an unreachable `expected_format:'text'` branch whose „21 zł"
  test certifies a route nothing can take; the `decimal` route still admits dashes the keypad refuses
  (212 cases can still submit garbage — the #1257 class narrowed, not closed); dead `serializeDecimal`
  on the dual path; 2 eslint errors in the new test file (not CI-gating); no QA item.

**GLM is the first of the three models to get both diffs merged.** The cross-cutting lesson still holds
in the other direction, though: g3 passes 711/711 including the PR's own hidden tests, and the review
still found five things worth fixing. The review step is not optional whoever drafts.

## B. Authoring — 48 cases, 3 pools, the v2 prompt + `selfcheck.py` as a tool the agent runs itself

Validator-clean in **1 round (grade4_math), 2 rounds (polski_grade4), 1 round (grade6_math)**; all three
replies independently re-verified `OK` afterwards. Gendered 2nd-person past forms: **0 of 150 texts**
(muse 0/144, committed Claude 4/145).

**Blind Opus grade, 48 packets, positions randomised: committed Claude 28, GLM 17, tie 3.**
The best result any non-Anthropic model has posted on this test (qwen 19–29, muse 11–35).

[... cut: per-pool authoring table and findings ...]

## C. GLM as the ai_layers REVIEWER — same 88 texts, same `review_v1` prompt, vs the same Opus verdicts

**agreement 0.55, reject-recall 0.28, reject-precision 0.94** (tp 15, fp 1, fn 39, tn 33).
qwen 0.50 / 0.22 / 0.86; muse 0.58 / 0.41 / 0.81.

GLM sits between the two on recall and is the most conservative of the three (1 false positive in 88).
It misses 72% of the rejects an Opus reviewer makes. **Verdict unchanged for the third time: not usable
as the review gate.** As with muse, none of these 88 texts are GLM's own, so this is a clean measure of
reviewing skill rather than self-grading.

## D. Operations, economics, throughput

- **Phase 1 spend: 928K input + 31.8M cache-read + 311K output** for the 7 code tasks.
  `total_cost_usd` in the result event is Anthropic pricing applied to GLM tokens — **fiction, do not
  report it**; the real figure is on the z.ai dashboard. Unlike muse, token counts ARE measurable
  (aggregate `usage` in the final `result` event; per-message `usage` is zeroed).
- **~33 output tok/s aggregate** (26–40 per run), and **89% of wall time is model time** — this is a
  latency-bound workload: the 54-minute g4 is GLM generating, not jest running. Median task 24 min
  against muse's ~5 min. This was measured at 7 then 10 concurrent sessions on one key.
- **No rate limiting observed** at 10 concurrent sessions; no stream-idle timeouts, no provider errors,
  0 retries. All 10 runs ended `subtype: "success"`.
- **Polish diacritics through Edit/Write are clean** — 0 mojibake, 0 `\u` escapes, proper UTF-8 across
  rewritten content JSONs and 150 authored texts.
- **No context wall** anywhere, including the 6K-line file.
- Gotchas: stderr always carries `[claude-code:unrecognized_model] {"model":"glm-5.3-flash"}` (harmless);
  it burns turns writing itself memory files into `CLAUDE_CONFIG_DIR` mid-task; **4 of 7 runs edited an
  existing test file that pins behaviour, including a ratchet** — brief it explicitly against that and
  diff test files before trusting a green run.
- The `glm-5.3` (non-flash) re-runs on the three partials were not needed for a verdict and were not run;
  every partial is a design divergence, not a capability failure, so a bigger model would not obviously
  change the outcome.
  **Still unrun as of 2026-09-21.** The only non-flash data is observational: 16 production lanes
  (20 launches) that five sessions ran on `glm-5.3` between 2026-09-19 and 2026-09-21 with no stated
  reason, next to 14 flash lanes in the same window. Opus review verdicts: a Critical on 5/14 reviewed
  `glm-5.3` lanes vs 2/14 flash (flash lanes were the larger worksheets tasks, so Majors per lane —
  1.4 vs 3.2 — track task size, not model); same failure classes in both tiers (tests fabricating an
  unproduced data shape, plan code transcribed verbatim, CI-only checks skipped); four `glm-5.3`
  launches produced nothing (account-wide 429s on 09-19). Unmatched tasks and briefs, so not a
  verdict — but no signal that the ~9× list price buys anything. The runner now refuses `glm-5.3`
  without `GLM_ALLOW_BIG=1` (replaced 2026-11-23 by a required model argument, section H).

## E. Verdict

| | GLM-5.3-flash (Claude Code) | muse-spark-1.3 | Qwen3.8-27B (local) |
|---|---|---|---|
| solved / partial / failed | **4 / 3 / 0** | 4 / 3 / 0 | 5 / 1 / 1 |
| both diffs through Opus review | **merge + merge** | merge + request-changes (MAJOR) | request-changes + merge |
| median wall | ~24 min | ~5 min | ~10 min |
| authoring vs committed Claude | **Claude 28 – GLM 17** | Claude 35 – muse 11 | Claude 29 – qwen 19 |
| rounds to validator-clean | 1 / 2 / 1 | 1 / 1 / 1 | 2 / 2 / 3 |
| as reviewer (reject-recall) | 0.28 | 0.41 | 0.22 |
| cost measurable? | **yes** (tokens) | no | yes (local) |
| data handling | z.ai paid sub (owner accepted) | contributor model: content may train | fully local |

**Recommendation: GLM-5.3-flash is the strongest non-Anthropic implementer tested so far for
small/medium repo fixes, under mandatory Claude review.** It is the only one of the three that never
failed a task outright, never hit a context wall, and got both reviewed diffs merged. Its cost profile
is the real trade: slow (2–4× muse wall time) but parallel-safe, so throughput is a concurrency question
rather than a latency one.

**Do not use it for:** the review gate (C), child-facing math authoring (B), and — untested here, but the
muse walker eval's evidence points the same way — the QA walker of record.

**Untested:** driving Playwright / the child-QA driver (no structural blocker; smoke it before committing
a loop to it), and the phase-4 walker eval, which the owner scoped out.

## E.2 As a child-QA walker — Opus 4/4, 123–87

Run the same day as the rest of this evaluation, in the grade-5 worktree against
`feat/grade5-math` @ eb27ae603: four klasa-5 cards (215, 213, 216, 267), GLM and a fresh Opus
control walking each from the same brief, own driver lanes and accounts, blind Fable judge per
pair on a 7 × 0–5 rubric. Full write-up, briefs, reports, screenshots and judgements:
`qa-reports/2026-09-18-glm-walker-eval/` in the grade-5 worktree (`SUMMARY.md` first).

| pair | card | GLM | Opus | recall cell |
|---|---|---|---|---|
| P215 | Rozkład na czynniki | 24 | **28** | 2 / 4 |
| P213 | Wielokrotności i dzielniki | 22 | **32** | 2 / 4 |
| P216 | NWD i NWW | 23 | **32** | 2 / 5 |
| P267 | Pola wielokątów | 18 | **31** | 1 / 5 |
| | total | 87 | **123** | 7 / 18 |

**Recall is the failure mode, exactly as in the muse walker eval.** On card 267 the verified union
held 7 real defects: Opus found 7/7, GLM 1/7, from the same screens — GLM looked at the kratka case
offering a decimal-comma key on a whole-number answer and did not file it. No GLM report contains a
single measurement; Opus's best finding on that card (a dimension label pixel-centred on the wrong
edge, with the leader-line fix located by contrast with another case) is a measurement.
Grading truth held in both arms — every app verdict in all 8 walks was recomputed correctly — which
is the same narrow fit muse showed: trustworthy at grading arithmetic, not at seeing what is wrong.
GLM also wrote its persona narrative in Polish against an English-report brief in 2 of 4 walks and
skipped the identity check in 3 of 4. It is slower than Opus per walk (19.5–28.6 min vs 12.6–16.9)
and its reports are ~40 % shorter.

A Sonnet arm was added on the same cards and control: **Sonnet 87, GLM 87, Opus 127/123** (Opus was
judged twice on the same reports — the ±4 spread is the rubric's noise floor). Recall points: Opus
19/18, Sonnet 7, GLM 7. They fail differently — GLM under-files what it photographed, Sonnet
over-claims beyond what a walker can observe (a pool attribution it could not see; a Major its own
session resolves) — and on card 267 the union of 7 real defects went Opus 7/7, GLM 1/7, Sonnet 0/7.
This is the measured number behind the CLAUDE.md rule „never Sonnet/Haiku for anything needing
judgement": on walk work Sonnet is not a cheaper Opus.

**Verdict: not the walker of record — and neither is Sonnet.** Note for anyone re-running this: the anonymiser scrubs clock
times to a token that reads as an unfilled placeholder, and the judges docked the arm that had
actually recorded its uptime — so the Opus margin is understated, not overstated.


[... cut: F: two findings about the repo itself (templated content, a lock name that is a wire format); G: artifact list ...]

## H. GLM-5.4 re-run, 2026-11-23

z.ai released `glm-5.4` (no flash variant exists; `glm-5.4-flash` is an unknown model). The owner asked
for it to be scored on the same tests. Arms A (7 code tasks), the A merge review, B (authoring) and C
(reviewer) were re-run with the September material unchanged. E.2 (walker) was not re-run, because its
grade-5 worktree, briefs and judge packets no longer exist.

**Method, and where it differs from September.**
- Same task prompts, the same issue files and the same pre-fix commits. The g1 stub was recovered from the
  September transcript.
- The sandboxes run on the `node_modules` their own lockfile pins (two September lockfiles, installed
  separately), since `main` has since dropped `zustand`.
- The authoring validator is `selfcheck.py` on the backend at `8e33c3c17c`, origin/main on the morning
  of 2026-09-18. The committed Claude side is the AI-layer sidecars at that same commit. It is the same
  text the September grader saw, and it predates the `ort_rzz` rewrite #1488.
- 5.3-flash's own September replies were rebuilt from its transcripts (Write + Edit replayed; all three
  re-verify `OK`). That makes possible a second blind A/B, **5.4 against 5.3-flash**. It is the cleaner
  comparison: one grader instance sees both GLM generations at once, so grader drift between September
  and November cancels out. The 5.4-vs-Claude grade did drift: the same committed grade-6 Claude texts
  scored didactic 1.92 in September and 1.52 now.
- Graders and merge reviewers are separate Opus 5.5 instances, effort medium, briefs unchanged.

### H.1 Running glm-5.4 inside Claude Code — two traps

1. **A fake „overloaded" 529.** Every Claude Code request to `glm-5.4` came back
   `529 [1305] The service may be temporarily overloaded`, even with one session and a trivial prompt,
   while plain `curl` calls and `glm-5.3-flash` worked. Bisected through a logging proxy, the trigger is
   the first block of Claude Code's `system` array, the attribution block
   `x-anthropic-billing-header: cc_version=…; cc_entrypoint=…;`. `glm-5.4` rejects any request that carries
   that block as a separate array element. The same text sent as a plain `system` string, or with the
   prefix renamed, goes through. **`CLAUDE_CODE_ATTRIBUTION_HEADER=0` removes the block**, and
   `glm_run.sh` now sets it for every model.
2. **A much lower concurrency ceiling.** With 7–9 sessions on the key, `glm-5.4` answered
   `429 [1302] Rate limit reached` within minutes, and runs died after 10 retries with zero turns. At 4
   live sessions a new one still drew only 429s; at **3** nothing retried all afternoon. 5.3-flash took 10
   in September. Other sessions on the same account may have been using GLM at the time, so read 3 as
   „what this account had free", not as a published limit.


[... cut: H.2-H.5: per-task, authoring, reviewer and throughput detail for glm-5.4 ...]

### H.6 Verdict

| | glm-5.4 | glm-5.3-flash |
|---|---|---|
| code: solved / partial / failed | **5 / 2 / 0** (one partial is a timeout) | 4 / 3 / 0 |
| both reviewed diffs | merge + merge, 0 majors | merge + merge, 0 majors |
| median code wall | ~40 m | ~24 m |
| authoring vs committed Claude | **GLM 30 – Claude 18** | Claude 28 – GLM 17 |
| authoring, head-to-head | **40 – 7 – 1** | — |
| grade-4 maths authoring | still loses 16–0 | lost 14–0 |
| as reviewer (reject-recall) | 0.50 | 0.28 |
| usable concurrency on this key | ~3 | ~8 (10 measured) |

**glm-5.4 is the better model on every quality axis measured.** In order of size: authoring quality,
which is the largest gain; reviewer recall; the lock-key trap; and test discipline. Two things do not
improve: the time it takes on a large file (g4 timed out at 2 h) and the specific maths-didactics
weakness. It costs about 1.7× the wall time per task, more than twice the output tokens and only
about a third of the parallelism. **The owner's ruling (`2026-11-23-glm-model-per-task`): no default model.
The caller picks flash or 5.4 per task, from the measured rows in the delegate-to-glm skill's model table.**
`glm_run.sh` now takes the model as a required argument; `GLM_ALLOW_BIG` is gone. The
„never" rows are unchanged: not the review gate, not child-facing maths authoring, not the walker (still
unmeasured for 5.4).

Artifacts (throwaway, outside the repo): `<scratch-dir>/glm54-spike-20261123/` holds the runners,
supervisor, proxy and probe, logs, scores, tallies and the requeued and overload logs. Sandboxes, packets,
grades and review diffs are under `/tmp/glm54-bake/`. Blind keys are in `<blind-keys-dir>/`.

## I. Opus 5.5 on the same tasks, judged blind by Opus 5.5 and Fable 5.2, 2026-11-23

The owner asked how glm-5.4 compares with Opus, judged by blind Opus and Fable 5.2 judges. This is the
first time Opus ran the A and B tasks itself; until now it had only been the reviewer and the grader.
Fable judging is an owner-requested experiment arm here. It does not lift `2026-09-30-delegation-models`
for other work.

**Method.**
- Opus 5.5 ran in the same sandboxes, with the same prompts, the same Sept-era `node_modules`, the same
  `selfcheck.py` and the same scorer, as a headless `claude -p --model claude-opus-5-5`.
- Each run had a fresh `CLAUDE_CONFIG_DIR`, so it saw no CLAUDE.md, memory or hooks, as GLM did. It ran at
  default effort.
- Four blind judges: an Opus 5.5 and a Fable 5.2 instance on the code, the same two on the texts. Each
  was a headless run with explicit model ids and a fresh config.
- The code judges got the issue, the task prompt and two diffs labelled X/Y, randomised per task and
  scrubbed of author names (0 found). They could read the full changed files and the base repo, and had to
  make at least three verified checks per task.
- The text judges got the September grader brief over 48 X/Y packets, Opus against glm-5.4.


[... cut: I.1-I.3: per-task tables and per-judge authoring scores ...]

### I.4 Verdict

- **Specified code: glm-5.4 matches or beats Opus on quality.** On hidden tests it went 5/2/0 against
  4/3/0, and both blind judges prefer it. It takes ~8× the wall time and runs a third as many sessions. Opus
  wins where speed matters, and on the very large file (g4: Opus finished in 15 min, GLM timed out).
- **Child-facing text: Opus stays clearly ahead**, 30–18 and 34–12. The exception is chart explanations
  (grade 6), which GLM wins under both judges. Opus-authored final text stays the rule. Where a GLM draft
  is allowed, glm-5.4 remains the better GLM drafter.
- **Review and walking are unchanged:** GLM is not used for either (C, E.2).

Artifacts: `<scratch-dir>/glm54-spike-20261123/` holds `claude_run.sh`, `opus_buildall.sh`,
`opus_runall.sh`, `logs-opus/` (with scores), `run_judges.sh`, `code_judge_brief.md`,
`build_code_packets.py`, `pair_opus.py` and `tally_code.py`. Sandboxes are in `/tmp/opus-bake/`, the blind
packets in `/tmp/blind-code/` and `/tmp/blind-auth/`, and the judges' output in `/tmp/blind-judges/`. Keys
are in `<blind-keys-dir>/` (`code_auth.json`, `auth_opus_auth.json`).
