# 05 — Operating model: how a day of work runs

## Sessions and the contract

I work in Claude Code sessions: on my desktop, or from my phone through remote-controlled dev boxes. A session is an Opus orchestrator. It plans, decides design, delegates and reviews.

Every session loads the same 101-line `CLAUDE.md` ([examples/11](../examples/11-CLAUDE.md)). It is a contract more than documentation:

- "You are the owner and long-term maintainer of this codebase." This line was added on 2026-11-12, taken from Anthropic's own prompting guidance. Told nothing about ownership, a model adds code beside existing code; told the code is its own, it consolidates.
- Look up my rulings before any choice, and record a new one in the same PR.
- One PR per feature. Land it yourself. Never deploy.
- A user-visible change is not done until a separate Opus instance has driven it in a running instance and looked at it.
- Which model does what, and at what effort.
- Pointers, not prose. Shell rules are enforced by a hook. Incident history lives in git, not in the file every session loads.

A rule that could be a check becomes a check ([`2026-10-03-agent-only-repo`](../examples/08-rulings/2026-10-03-agent-only-repo.md)). The November 2026 process audit found the instruction files at 30 KB at the root plus 43 KB in the subtrees, so they were trimmed again.

## Rulings and decision pages

Two words, never swapped.

### Ruling

A file in `docs/decisions/` that binds every later session and beats prose anywhere else. It has:

- **front matter:** id, date, status, kind, scope, source, who ruled, what it supersedes or amends, which test enforces it;
- **one line of ruling** (at most 280 characters);
- **a short body:** my words, verbatim where possible, and the evidence.

`scripts/decisions.py` ([examples/08](../examples/08-decisions.excerpt.py)) has these commands:

- `search`: ranked, policy first;
- `list`: active policies only;
- `show`;
- `check`: CI validation;
- `new` / `record`: drafts a ruling from a decision page's parsed answer.

There are 1,444 rulings, of two kinds:

- **policy** binds work across features: a process, a model choice, a rule for an age band;
- **pick** is one label, layout, asset or content choice for one subject. It is recorded once and never restated in docs.

Most are picks. Superseded rulings stay, with `superseded_by`, so the trail of re-evaluation is readable (65 so far). Five real ones are in [examples/08-rulings/](../examples/08-rulings/).

### Decision page

When an agent needs me to look or listen, `present-decision` ([examples/08](../examples/08-present-decision-SKILL.excerpt.md)) works like this:

- The agent writes a small JSON manifest and the builder renders one static page. The agent writes no markup and never reads the page back.
- It hands me one link and carries on with work that does not depend on the answer.
- I click through and paste a block back into the chat, which the builder parses. A page of kind `ruling` or `choice` becomes ruling files.
- Pages holding personal data go only to the owner-only host. Others can go to a host the contributor can open too.

599 of the 1,444 rulings came from pages, 637 from chat.

## Lanes: Opus decides, GLM implements, Opus reviews

- **Opus 5.5** authors docs, specs and plans, decides design, walks the UI and reviews.
- **A review is always a separate Opus instance** with a fresh context and a reviewer brief. It is never the author's session.
- **GLM** (z.ai, run inside the same Claude Code harness through an Anthropic-compatible endpoint) is the default implementer for specified work: a reproducible bug, code from a spec or test, a mechanical refactor, a validator-backed draft. Briefs forbid editing existing tests. Every GLM round is reviewed by Opus before it lands.
- **Parallel lanes** run in separate git worktrees, or on strictly disjoint file lists.
  - No subagent, reviewers included, runs a state-writing git command in the shared main checkout; every brief says so.
  - Lanes run only targeted tests, never the full suite.
  - UI lanes render at 360 px before review.
- **No Sonnet, no Haiku.** Cost is controlled with Opus effort levels (low for mechanical, medium otherwise, high for hard or long unattended runs) or by handing the work to GLM.

Measured lane budgets from the course playbook:

| | |
|---|---|
| GLM fix package | 1–3.5 h wall time per round; median 2 Opus review rounds per package |
| Opus review of one GLM round | 10–30 min |
| Concurrent GLM lanes on one key | flash: 8 clean; GLM-5.4: 3 |

## Evaluations set the routing, and get re-run

The routing above is not taste. [examples/03](../examples/03-external-coding-models-evaluation.excerpt.md) is the evaluation behind it.

The September run compared GLM-5.3-flash, muse-spark and a local Qwen3.8-27B:

- **Arm A, code:** 7 real repo tasks rebuilt at their pre-fix commits, scored by the PRs' hidden tests.
- **Arm B, authoring:** 48 content cases, graded blind against the committed text.
- **Arm C, reviewer:** the same 88 texts with known Opus verdicts, scored by reject-recall.
- **Walker evaluation:** 4 child-QA walks against Opus controls, judged blind.

GLM ran inside Claude Code itself, so the run isolates the model rather than model plus harness.

| Result (September) | |
|---|---|
| Code | GLM-5.3-flash 4 solved / 3 partial / 0 failed; both reviewed diffs merged |
| Authoring | loses to Claude 17–28 |
| Reviewer | reject-recall 0.28 |
| Walker | GLM 87, Sonnet 87, Opus 123–127 |

The rule that came out: implement yes; review, walk and child-facing maths no.

**Local Qwen, September 2026.** Free local tokens made a self-hosted model worth testing for offload: Qwen3.8-27B served with vLLM on my desktop GPU (RTX 3090), run through Qwen Code on the same arms.

| Result (2026-09-14/15) | Qwen3.8-27B (local) |
|---|---|
| Code | 5 solved / 1 partial / 1 failed; it hit the context wall twice on a 6,000-line file |
| Authoring vs committed Claude text | 19–29 |
| Reviewer reject-recall | 0.22 (precision 0.86) |

Operating it taught its own lessons. The default `reasoning_effort` (xhigh) was 84× slower on trivial prompts (243 s vs 3 s). Long single-shot briefs came back with empty content and `finish_reason: stop` 3 times out of 3, while the same task succeeded through an agent harness.

Then I asked it a narrower question: could it audit all 2,574 AI-generated second hints in the klasa-4 maths course for semantic defects that the deterministic gate cannot see (indirect answer leaks, restating instead of narrowing, above-grade wording)?

- The prompt was calibrated on 40 cases over three revisions. Version 2 added an operational leak test ("if the child answers the hint's question, what do they hold?").
- Version 3 dropped the model's self-reported confidence. It came back "high" on 40 of 40 and carried no signal.
- Two independent passes: all 2,574, then a re-audit of the ~300 that flagged.

The verdict: **useful as a pre-filter for one well-defined defect class, not as a judge.** Its flags became a worklist for four Opus lanes, which rewrote 170 hints, each reviewed before merge. Two new deterministic validator rules (`gendered_past`, `continuation_opener`) made the mechanical classes impossible to ship again.

On 2026-09-21 I decommissioned the local text endpoint and gave the GPU to Qwen-Image instead. That is where a local model paid off ([02-images.md](02-images.md)). The September run also covered the Muse CLI; its data-sharing terms ruled it out for this repo's content whatever the scores.

**On 2026-11-23 GLM-5.4 shipped, and I re-ran all three arms on the same tasks.**

| | glm-5.4 | glm-5.3-flash |
|---|---|---|
| code: solved / partial / failed | 5 / 2 / 0 | 4 / 3 / 0 |
| authoring vs committed Claude text | **30–18 for GLM** | 17–28 |
| reviewer reject-recall | 0.50 | 0.28 |
| median code wall time | ~40 min | ~24 min |
| usable concurrency | ~3 | ~8 |

Then Opus 5.5 ran the same code and authoring tasks, judged blind by Opus 5.5 and Fable 5.2. On specified code GLM-5.4 matched or beat Opus on quality, at about 8× the wall time. On child-facing text Opus stayed clearly ahead (30–18 and 34–12).

The ruling that followed (2026-11-23): no default GLM model; the caller picks flash or 5.4 per task from the measured rows in the delegation skill. The "never" rows are unchanged.

The same recipe settled Opus vs Fable on 2026-09-30:

- one real Phase-1 document;
- two authors;
- random labels, author strings scrubbed;
- two judges from different models;
- at least three verified claims per criterion.

The decision doc says it is re-run when either model ships a new version.

## Agents land their own PRs

"Delivered" means merged ([`2026-10-28-agents-land-their-prs`](../examples/08-rulings/2026-10-28-agents-land-their-prs.md)):

- Right after `gh pr create` the session runs `scripts/pr_land.py` in the background. It arms auto-merge and wakes the session on merge, red CI, conflict or timeout, with next steps.
- A **Stop hook** blocks ending a turn while a PR the session touched is open, not held and unwatched.
- A **prompt hook** reports merges and reds the session has not seen yet.
- `bash_guard` blocks a raw `gh pr merge --auto`, because arming auto-merge and walking away was exactly the failure: seven PRs in three weeks needed me to notice.
- CI's required checks are the gate, not me. A PR waits only if I label it `hold`.
- Leftovers that need my ruling go into **one** follow-up checklist issue per delivery, not scattered TODOs.

## Request-file transport for batch LLM work

Batch authoring (AI text layers, error tagging) does not call a model API from a script. `generate_ai_layers.py` writes each prompt it would send as a request file, named by a hash of the prompt, and exits with code 3. Agents on the Claude subscription answer each file, Opus as author and a separate Opus as reviewer. The script is run again, and it repeats until it exits 0.

What this buys:

- No API keys in the pipeline.
- Resumable batches: finished batches checkpoint, and a re-run only asks for what is missing.
- A deterministic validator between author and reviewer.
- An exact record of what was asked.

The pilot had compared API-style CLI calls at about $0.116 per case before this transport was chosen (2026-08-19).

## What I actually do in a day

- Answer decision pages: picks among pictures, a listening page, a UI mock.
- Rule on questions that need a product call, in chat. They become ruling files.
- Start and steer orchestrator sessions on the next course, feature or audit.
- Read what reaches me: escalated issues (`status:needs-human`), the weekly QA digest, failing items.
- Review courses in the admin panel when I choose to.
- Re-run an evaluation when a model ships, or when something that used to pass starts missing.
