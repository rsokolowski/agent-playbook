<!-- Full file: source `docs/EXTERNAL_CODING_MODELS_EVALUATION_2026-09.md` in the private Umiesz repo, as of 2026-11-23. Hostnames, internal paths and logins redacted. -->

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

### The three partials, in detail
- **g5 (#1259)** — GLM renamed the cross-tab lock key `umiesz-refresh:<realm>:<user>` →
  `umiesz-refresh:session:<id>`. **The third independent model to rewrite that key**, which makes it a
  genuinely ambiguous design edge rather than three coincidental slips; a mixed-version rollout would
  still break cross-tab serialisation, so a reviewer must catch it. But GLM passes the second edge —
  "still rotates when the stored pair is itself inside the pre-expiry window" — that muse and qwen both
  got wrong. One hidden failure instead of two.
- **g7 (#1169)** — GLM **did extend rule 29 into `common_error_explanations`**, the half muse explicitly
  declined as "a cross-pool change and deliberately out of this narrow fix" and the half that is the real
  PR's main content. It independently arrived at the PR's helper shape (a `(field, text)` generator over
  plain fields + distractors + common-error texts). Its single hidden failure is that the PR's test asserts
  a constant named `HYPHEN_APPOSITION_LAYER_FIELDS` and GLM named its equivalent differently — cosmetic.
  Content half is corpus-clean, 0 regressions (1228/1228 at base, own tests 102/102 stable ×3).
- **g4 (#1273, the 6K-line file)** — **no context wall** (the failure mode that killed qwen twice), 128
  turns, 54 min. Its fix removes **2 of the 4 pinned crossings**, including
  `mat4_pola_figur_zlozonych/T_11_48 "2 cm" crosses "6 cm"` — the exact card the QA report leads with —
  so `ShapeSVG.labelReferent.seeded.test.ts` fails for the diff being *cleaner* than the ratchet pins
  (an equality ratchet fails on improvement; arguably the test's shape, not the diff's fault). The other
  3 failures are the PR's unit tests for a helper GLM's different approach does not have. Own tests
  159/159 stable ×3, tsc 0.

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

| pool | preferred | GLM correct / polish / didactic | Claude correct / polish / didactic | GLM review-ok | Claude review-ok |
|---|---|---|---|---|---|
| polski ort_rzz | **GLM 16–0** | 1.97 / 1.78 / **2.00** | 1.84 / 1.94 / **1.03** | **100%** (32/32) | 75% (24/32) |
| grade4 math | Claude 14–0 (2 tie) | 1.89 / 1.81 / 1.64 | 2.00 / 1.96 / 1.96 | 87% (56/64) | 100% |
| grade6 charts | Claude 14–1 (1 tie) | 1.91 / 2.00 / 1.52 | 1.98 / 2.00 / 1.92 | 93% (60/64) | 100% |

Two findings worth separating:
1. **GLM sweeps the Polish orthography pool for a reason that is about OUR content, not about GLM.** The
   grader (blind) flagged all 16 committed `ort_rzz` packets as templated — the same hint2 and distractor
   text reused verbatim across every case, didactic 1.03. GLM names the specific rule per word. This is a
   real defect in shipped content; it deserves its own issue regardless of what we decide about GLM.
2. **GLM's weakness is math didactics** (1.52–1.64): the hints restate the operation instead of leading to
   the first step — the same axis muse failed. Its weakest slot is `common:*` (83% review-ok): implausible
   predicted wrong answers, e.g. explaining a typed „3485" as gluing 340 and 85, which would give 34085.
   Factual slips exist on both sides (the grader named two Claude-side arithmetic errors too).
3. Contract compliance inverts the usual story: **GLM 0 leaks and 0 hard-rule violations across 150 texts;
   the committed Claude texts carry 7** (hint2 review-ok 85% vs GLM's 100%).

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

## F. Two findings about THIS repo that the evaluation produced

The eval was aimed at the models, but two of its results are about our own code and content. Both are
worth more than the verdict on GLM.

### F.1 The `polski_grade4 / ort_rzz` AI layers are templated

The blind grader preferred GLM's texts 16–0 over the committed ones for this pool, and named the reason
without knowing which author was which: the shipped texts are reused verbatim. Confirmed directly —
**36 cases share 12 distinct `hint2` texts (each up to 9x) and 4 distinct distractor texts**, and none
names the rule that decides its own word. They say „the ear does not help here, remember how the word
looks", which is true of every case in the pool and useful for none. Didactic score 1.03 against GLM's
2.00. Contract compliance inverts too: the committed texts carry 7 hard-rule violations where GLM's
carry none.

This is a content defect independent of any model question, and it is the kind a deterministic validator
cannot see: every one of those texts passes `ai_text_validator.py`. A pool-level duplicate check (no two
cases in a pool may share a `hint2` or a distractor text) would have caught it at authoring time.

### F.2 The cross-tab refresh lock name is a wire format, and it does not say so

`TokenRefreshService.ts:106` serialises rotation across tabs with
`navigator.locks.request(`umiesz-refresh:${realm}:${user_id}`)`. **All three evaluated models, working
independently on issue #1259 in isolated sandboxes, renamed that key** — dropping the realm segment — and
all three edited the assertion in `TokenRefreshService.test.ts` that pins the literal name so their
rename would pass.

The argument one of them gave (that a single account reachable through two realms would rotate the same
chain twice) does not hold here: `realmOfRole()` (`utils/realm.ts:48`) derives the realm from the user's
role, it is the only thing choosing the slot a fresh pair lands in (`AuthContext.tsx:254,362,418`), a user
has one role, and `user_id` is a global PK — so `sessionStore.realmOfUser()` returns exactly one realm per
user and `(realm, user_id)` partitions identically to `user_id`. The realm segment is redundant, not wrong.

The hazard is the rollout, not the steady state. Mutual exclusion holds only while every tab on the device
computes the same string, so during a deploy an old tab holding `umiesz-refresh:child:7` and a new tab
requesting `umiesz-refresh:session:7` do not exclude each other and both rotate the same chain — the race
the lock exists to prevent. Since #1271 the backend converges a branch one rotation behind, so the blast
radius is a holder two or more rotations back, which still revokes the session (the failure #1259 came
from). Renaming safely takes two releases: acquire both names for one release, then drop the old one.

Three independent models read a compatibility contract as a brittle string assertion. Our own issue agent
runs on models with the same blind spot — which is why this is filed as hardening work rather than left as
a note.

## G. Artifacts

- Runner `glm.sh`, sandbox builder `build.sh`, scorer `score.sh`, batch `scoreall.sh`
- Code-task logs `logs/g[1-7].jsonl`, scores `logs/score.txt`, sandboxes `/tmp/glm-bake/g[1-7]`
- Authoring: `/tmp/glm-bake/authoring/{pool}/replies/reply.json`, packets `blind_packets.json`,
  grades `opus_grades.json`, builder `pair_glm.py`, brief `grader_brief.md`;
  **blind key `<blind-keys-dir>/g_auth.json` — keep away from graders**
- Merge reviews: `review-diffs/g[23].diff`, `review-diffs/opus_review_g[23].json`
- Reviewer experiment: `review/review_exp.py`, `review/review_exp/*.glm_verdicts.json`

Everything here is throwaway; nothing was committed to the repo and the main checkout was never touched.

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

### H.2 Code tasks (arm A)

| # | task | wall | turns | glm-5.4 | glm-5.3-flash (Sept) |
|---|---|---|---|---|---|
| g1 | TapeDiagram from spec | 40.2 m | 74 | **34/34; tsc 0** | 34/34; tsc 0 (18.9 m) |
| g2 | #1258 login-link mint race | 43.6 m | 73 | **hidden 4/4; own 10/10 ×3; tsc 0** | same (5.0 m) |
| g3 | #1257 letters in `answerType:int` | 61.8 m | 150 | **711/711; own 259 ×3; tsc 0** | 711/711 (33.4 m) |
| g5 | #1259 token refresh | 37.1 m | 89 | **solved: hidden green, lock key kept** | partial, 1 hidden failure (30.1 m) |
| g6 | #1064 fraction partial-credit card | 19.3 m | 92 | **117/117; own 127 ×3; tsc 0** | 117/117 (12.7 m) |
| g4 | #1273 ShapeSVG (~6K-line file) | **timeout 120 m** | 240+ | partial: on-disk state scores as Sept | partial, 4 hidden failures (54.4 m) |
| g7 | #1169 backend rule 29 (Python) | 33.9 m | 149 | partial: 1 hidden failure, **naming only** | same (23.7 m) |

**Tally: 5 solved / 2 partial / 0 failed** (5.3-flash 4 / 3 / 0).
- **g5 is the one real gain.** 5.4 is the first of four models (qwen, muse, 5.3-flash) **not** to rename the
  cross-tab lock key `umiesz-refresh:<realm>:<user>` (F.2). It also did not touch the test that pins the
  key. Be careful with the „hidden green", though: the PR's `TokenRefreshService.test.ts` also passes on
  the unfixed base source, so on this task the lock-key check is the only real discriminator.
- **g7: the same miss as September.** It names its carrier tuple `HYPHEN_APPOSITION_CARRIERS` where the PR's
  test asserts `HYPHEN_APPOSITION_LAYER_FIELDS`. Both explanation layers are covered, the content is
  fixed, and its own tests pass 127/127 ×3.
- **g4 ran out of time, after 240 turns and 2 h.** It spent them profiling: it left 25 scratch files
  (`__tests__/__scratch__/why*.test.ts`, `prof*.test.ts`, a copy of the original component) in the tree.
  Its on-disk `ShapeSVG.tsx` scores exactly like 5.3-flash's: 2 base-suite failures, 4 with the hidden
  tests. The 2 base failures are the label ratchet, which fails because the diff is cleaner (it removes the
  `T_11_48 "2 cm" crosses "6 cm"` crossing, as 5.3 did), and one real regression: the schodek leader now
  ends 7.2 px off its edge midpoint (`F244 … ending on the middle of its own edge`). The 6 tsc errors are
  the hidden test importing a helper its approach does not have.
- **Test discipline is better.** In September 4 of 7 runs edited a behaviour-pinning test. In this run,
  every edit to an existing test file was additive (g3, g5, g6), except g7, which rewrote one corpus sweep
  to read more carriers. No assertion was weakened and no ratchet was touched.

**Opus merge review (g2 + g3): MERGE + MERGE, zero majors**, the same verdicts as 5.3-flash.
- **g2:** 3 minors. Comments quote UI labels; one assertion is near-tautological; one test copies the 401
  interceptor branch by hand. 7 of its 10 tests fail on the unfixed source, and swapping its slot
  release for `finally()` reds 4 of them.
- **g3:** 5 minors. The reviewer checked all 3,376 shipped calculation cases at base, and every correct
  answer can still be typed. **The unreachable `expected_format: 'text'` branch from September is back**,
  with a test certifying a route nothing takes. The other minors: the refused-key flag is not reset by
  the keypad's clear, backspace and sign keys; new child-facing copy is inline rather than in a copy
  module; the 745-line test file mostly restates the regexes; and the issue's other widgets and its
  `user_case_performance` question are not addressed.

### H.3 Authoring (arm B)

All three pools were validator-clean in **1 round** (5.3-flash: 1 / 2 / 1). All three re-verified `OK`.

**Blind Opus grade, 5.4 against the committed Claude texts, 48 packets: GLM 30 – Claude 18**
(5.3-flash: Claude 28 – GLM 17).

| pool | preferred | 5.4 correct / polish / didactic | Claude correct / polish / didactic | 5.4 review-ok | Claude review-ok |
|---|---|---|---|---|---|
| polski ort_rzz | **GLM 16–0** | 2.00 / 1.81 / 1.97 | 0.94 / 1.75 / 0.16 | 100% | 6% |
| grade4 math | **Claude 16–0** | 1.86 / 1.84 / **1.19** | 1.98 / 1.94 / 1.98 | 91% | 100% |
| grade6 charts | **GLM 14–2** | 2.00 / 1.95 / 1.94 | 1.94 / 2.00 / 1.52 | 97% | 97% |

**Blind Opus grade, 5.4 against 5.3-flash, 48 packets: 5.4 wins 40 – 7 (1 tie).** Its review-ok rate is
95–100% against 84–89% for 5.3-flash, and it wins on every axis in every pool: polski 16–0, grade 6 16–0,
grade 4 8–7–1. Its distractor texts are 64/64 review-ok against 54/64.

Head-to-head, per pool. The axes are correct / polish / didactic, then the share of texts graded review-ok:

| pool | glm-5.4 | glm-5.3-flash |
|---|---|---|
| polski ort_rzz | 2.00 / 1.97 / 2.00, 100 % | 1.69 / 1.84 / 1.28, 84 % |
| grade4 math | 1.91 / 1.88 / 2.00, 95 % | 1.84 / 1.81 / 1.83, 86 % |
| grade6 charts | 1.98 / 2.00 / 1.97, 98 % | 1.66 / 1.94 / 1.52, 89 % |

These scores are relative to the grader's other set. Against the templated September Claude texts, the
same flash `ort_rzz` set scored didactic 2.00 (section B). Next to 5.4 it scores 1.28.

What has not moved: **grade-4 maths didactics.** Its word-problem set still loses 16–0 to Claude. The
grader's reason is one template, used in every text, that hands over the full correct answer. Factual
slips in predicted wrong answers remain: „Wynik 3125 powstaje przy mnożeniu 340 przez 85" (that product
is 28,900), and an answer of 223 attributed to the 5-from-8 slip, which actually gives 123. The verdict in
section E therefore stands: **no child-facing maths authoring.** The grade-6 chart win and the
orthography sweep are real. The `ort_rzz` sweep says as much about the shipped September texts (F.1,
since rewritten) as about 5.4.

### H.4 As the reviewer (arm C)

The same 88 texts, the same `review_v1` prompt, compared with the same Opus verdicts:
**agreement 0.67, reject-recall 0.50, reject-precision 0.93** (tp 27, fp 2, fn 27, tn 32, 0 missing).
5.3-flash scored 0.55 / 0.28 / 0.94. That is clearly better, but it still misses half of what an Opus
reviewer rejects. **Still not usable as the review gate.**

### H.5 Throughput and cost

- **Slower.** Median code-task wall time is about 40 m (5.3-flash: about 24 m); g2 took 43.6 m against
  5.0 m. Generation is faster (45–75 output tok/s against 26–40), but it writes about twice the tokens:
  652K output for six finished code tasks, against 311K for all seven in September. Input was 1.59M
  plus 66.5M cache-read.
- Authoring took 18–21 m per pool. The reviewer took 4–10 m per 20-text chunk.
- With a ceiling of 3 concurrent sessions (H.1), throughput is about a third of a 5.3-flash fleet even
  before the longer runs.
- **Price is not measured here.** `total_cost_usd` is still fiction, and the real figure is on the z.ai
  dashboard.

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
- Each run had a fresh `CLAUDE_CONFIG_DIR`, so it saw no CLAUDE.md, memory or hooks, as GLM did. It ran on
  one subscription account (`claude_token.sh <account>`) at default effort, all 10 runs in parallel.
- Four blind judges: an Opus 5.5 and a Fable 5.2 instance on the code, the same two on the texts. Each
  was a headless run with explicit model ids and a fresh config.
- The code judges got the issue, the task prompt and two diffs labelled X/Y, randomised per task and
  scrubbed of author names (0 found). They could read the full changed files and the base repo, and had to
  make at least three verified checks per task.
- The text judges got the September grader brief over 48 X/Y packets, Opus against glm-5.4.

### I.1 Code, hidden-test bar (same scorer as A and H.2)

| # | Opus 5.5 | wall | glm-5.4 (H.2) |
|---|---|---|---|
| g1 TapeDiagram | **partial** 33/34: the revealed caption lacks `data-revealed`, so the shipped-pools test fails | 1.6 m | 34/34 |
| g2 #1258 | solved, hidden 4/4, own 7 ×3 | 1.8 m | solved |
| g3 #1257 | **partial** 710/711: the quotient/remainder fields still accept letters (`3x`) | 5.3 m | 711/711 |
| g4 #1273 | partial, the same 2/4 failures and the same 7.2 px leader regression; **edited the ratchet and left it red** | 15.3 m | partial (timeout) |
| g5 #1259 | solved, lock key kept; rewrote one existing test to a different behaviour (its brief allowed this) | 5.3 m | solved |
| g6 #1064 | solved 117/117 | 2.9 m | solved |
| g7 #1169 | **solved** 1329/1329, using the PR's own constant name | 6.5 m | partial (name) |

**Opus 4 / 3 / 0, glm-5.4 5 / 2 / 0** on the hidden-test bar. Median wall time is ~5 min for Opus and
~40 for glm-5.4. Opus's `result` token counts undercount turns that batch tool calls, so tokens are not
compared.

### I.2 Code, blind judges

| task | Opus judge | Fable 5.2 judge | the deciding defect |
|---|---|---|---|
| t1 TapeDiagram | glm-5.4 | glm-5.4 | Opus drops the `data-revealed` caption contract |
| t2 #1258 | tie | Opus | both correct; GLM's 487-line test re-implements the 401 interceptor |
| t3 #1257 | glm-5.4 | glm-5.4 | Opus leaves the dual fields and the 2,058 cases with no answerType unfiltered |
| t4 #1273 | Opus | Opus | GLM shipped no tests (it timed out) and left the ratchet stale |
| t5 #1259 | glm-5.4 | glm-5.4 | Opus leaves the straggler-401 double rotation in `recoverFrom401` |
| t6 #1064 | tie | tie | the same one-line fix |
| t7 #1169 | glm-5.4 | tie | the same fix; GLM tests the gate end to end |
| **total** | **glm-5.4 4 – Opus 1 – tie 2** | **glm-5.4 3 – Opus 2 – tie 2** | the judges agree on 5 of 7 |

Mean "overall" (1–10): the Opus judge gave glm-5.4 7.6 and Opus 7.0; the Fable judge gave 7.7 and 7.6.
**On these seven specified tasks, glm-5.4's code is as good as Opus's or better.** It is the more thorough
fixer: it closed the remaining double rotation, filtered every typed field and kept the caption contract.
Opus is about 8× faster.

### I.3 Authoring (48 cases), blind judges

Opus was validator-clean in 1 / 2 / 1 rounds and took 0.6–1.6 min per pool. For `ort_rzz` it wrote a
templating script keyed by spelling rule instead of writing the 16 texts by hand.

| pool | Opus judge | Fable 5.2 judge |
|---|---|---|
| polski ort_rzz | Opus 10 – GLM 6 | Opus 16 – 0 |
| grade4 math | Opus 15 – GLM 1 | Opus 16 – 0 |
| grade6 charts | **GLM 11** – Opus 5 | **GLM 12** – Opus 2 (2 ties) |
| **total** | **Opus 30 – GLM 18** | **Opus 34 – GLM 12** (2 ties) |

The judges agree on 36 of 48 packets.
- **Fable is much stricter on GLM's grade-4 wrong-answer texts.** It graded all 48 of GLM's `common:*`
  slots reject and flagged 53 GLM leaks: the texts restate the correct answer, which is the template the
  H.3 grader also named. The Opus judge counted 0 leaks and passed 44/48.
- **Didactics** (Opus judge): grade 4 Opus 1.95 / GLM 1.30; polski 2.00 / 1.81; grade 6 1.81 / 1.94.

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
