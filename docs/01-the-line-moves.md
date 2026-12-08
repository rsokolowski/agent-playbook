# 01 — The line moves

## The thesis

I treat my own attention as the scarce resource, and I keep re-measuring which steps still need it.

The audio pipeline's design doc says so outright: "Owner attention is the scarcest resource in this pipeline; a transcriber artefact must never consume it." Machines run a check first, and I come last, aimed only at what they cannot vouch for.

Every move of the line is backed by data:

- **QA approval.** Human approval of agent QA passes was dropped after 1,818 approvals against 2 "needs work" (ruling [`2026-11-09-qa-agent-pass-is-approval`](../examples/03-rulings/2026-11-09-qa-agent-pass-is-approval.md)).
- **Reviewer model.** The Opus/Fable split for author and reviewer was settled by a blind A/B. Both judges, including the Fable one, preferred the Opus-written document at equal cost.
- **GLM lanes.** GLM's lanes come from replaying seven real repo tasks against their hidden tests. That evaluation was re-run when GLM-5.4 shipped ([examples/04](../examples/04-external-coding-models-evaluation.md)).

The line also moves back toward me when the evidence says so. On 2026-11-30 I failed 7 of 14 generated scenes that our own agent check had passed. The inspection method was rewritten that day, and for that course I went back to picking among several candidates ([02-images.md](02-images.md)).

What makes this work over months is that judgement becomes an artifact:

- Every decision I make becomes a ruling file that agents search before any choice ([examples/03-decisions.py](../examples/03-decisions.py)).
- Every picture I reject adds a lesson to the image skill ([examples/02](../examples/02-generate-assets-SKILL.excerpt.md)).
- Every class of mistake I keep filing becomes a one-key preset in the review panel ([examples/07](../examples/07-review-panel-uplift-design.md)).

The repo is built for agents only: "Only agents read this repo's code and docs; the owner reads decision pages and the app" ([`2026-10-03-agent-only-repo`](../examples/03-rulings/2026-10-03-agent-only-repo.md)).

## Timeline

Dates are when the ruling was made. A linked id is included in [examples/03-rulings/](../examples/03-rulings/); for the rest, the essence is quoted.

| Date | What moved | Direction | Evidence that triggered it |
|---|---|---|---|
| 2026-07-26 / 2026-07-30 | **Agents never deploy, and neither do I by hand.** "An agent may prepare a deploy decision, never run it." Four days later, production promotion became a cron job on the prod host that ships the newest green build when the QA and smoke gates pass. | to deterministic gates, never to a model | Never loosened for models; every later autonomy ruling repeats it. What changed over time is what the gates accept: smoke gate (08-29), rollback drill before every promotion (09-29), agent QA pass as approval (11-09). See [06](06-unattended-loops-and-gates.md). |
| 2026-08-06 | **Two agents become one.** The feedback agent and the QA agent, each with its own database and status machine, are replaced by one issue agent working one queue: GitHub issues. | consolidation | One queue in place of two databases, two claim mechanisms and two status machines (issue-agent runbook). About 2,300 commits titled "Merge issue fix PR" have come from that one loop since. See [06](06-unattended-loops-and-gates.md). |
| 2026-08-07 → 2026-10-29 | **Audio approval** shrinks in four rulings: from per-clip human approval on a staging page; to folding into the review panel's "done"; to publishing every clip Whisper clears (08-17); to "all audio is approved by default and I review only whisper mismatches (there are none)" ([`2026-10-29-review-done-not-audio-approval`](../examples/03-rulings/2026-10-29-review-done-not-audio-approval.md)). | me → agent + Whisper | My reasoning on 08-17: "the neural clip is already better than the browser fallback", and Whisper checks 100% of clips. The per-clip staging page was never even built. See [03](03-audio.md). |
| 2026-09-07 / 2026-10-03 | **No small models for judgement**, then no Sonnet at all ("No sonnet."). Cost is controlled with Opus effort levels instead. | removed a tier | In a blind-judged walker evaluation, Sonnet scored 87, the same as GLM; Opus scored 123–127 on the same cards. On one card with 7 verified defects: Opus found 7, GLM 1, Sonnet 0. |
| 2026-09-14 → 2026-09-21 | **Local text model.** Qwen3.8-27B on my desktop GPU is tested as a zero-cost first pass: 7 replayed repo tasks, 48 authoring cases, the reviewer test, then an audit of 2,574 AI-written hints. It ends as a hand-run pre-filter only, and on 09-21 the text endpoint is decommissioned and the GPU goes to image generation. | tested, bounded, then retired | Code 5/1/1 with two context-wall failures; authoring 19–29 against Claude; reviewer reject-recall 0.22. As a hint auditor: a useful pre-filter for one defect class, not a judge (its self-reported confidence was "high" on 40 of 40). Its flags led to 170 Opus rewrites and two new validator rules. See [05](05-operating-model.md). |
| 2026-09-18 | **GLM becomes the default implementer** for specified work, but never reviews, never walks the UI, never writes child-facing maths ([`2026-09-18-glm-default-implementer`](../examples/03-rulings/2026-09-18-glm-default-implementer.md)). | to a cheaper model, with fences | 7 replayed repo tasks: 4 solved, 3 partial, 0 failed; both reviewed diffs merged. As a reviewer it caught only 28% of the texts it should have rejected. |
| 2026-09-21 → 2026-10-13 | **Image generation.** Self-hosted Qwen-Image goes from "desktop only, used by hand, no agent may add it to a pipeline", to a shared GPU service that agents call from batch jobs (10-10), to "all new pictures" (10-13), replacing Recraft and Gemini for the entire art pipeline. | me → agent | It started with 8 of 8 consistent mascot re-poses, then probes showing it works as a free candidate source with overgeneration and a human pick. It ended as the whole art pipeline: ~2,600 pictures from ~7,700 takes in 199 agent-written batches, plus a live photo-avatar feature. See [02](02-images.md). |
| 2026-09-23 → 2026-11-30 | **QA second opinion.** The QA validator's second-opinion review pass is switched off, then deleted for good. | process removed | It was the Fable second-opinion pass, switched off on 09-23 during the move off Fable. Turning it back on stayed my call, I never made it, and the code was deleted on 11-30. |
| 2026-09-30 | **Reviewer model.** "Opus writes, Fable reviews" becomes "Opus writes, a separate Opus instance reviews". | model swap | Blind A/B on a real 1,200-line curriculum map. Totals: Opus judge 48 vs 42, Fable judge 51 vs 44, both for the Opus map; cost was similar. The rule to re-run it when either model ships a new version is written into the decision. |
| 2026-10-03 → 2026-10-28 | **Merging.** Agents push and merge on green without asking. Later they also own the PR until it lands: they watch CI, fix reds and conflicts, and only wait if I label it `hold` ([`2026-10-28-agents-land-their-prs`](../examples/03-rulings/2026-10-28-agents-land-their-prs.md)). | me → CI as the gate | In three weeks, seven PRs needed me to notice a red build or a conflict that the agent had walked away from. |
| 2026-10-06 | **Golden-set yardstick.** Reference grades for the open-answer grader come from Opus (three blinded runs plus a separate Opus review of disagreements), not from the production grader. "Production grader models are contestants, not the yardstick." | re-anchored | The bands had been fitted to the production model, so a better model looked worse for disagreeing with it. |
| 2026-10-20 | **AI explanation texts.** My read of hints and explanations moves after release: "this is something I just approve and review postfactum". | ship gate removed | The authoring rule stays: Opus authors, a deterministic validator checks, a separate Opus reviews. Only my own read moved. |
| 2026-11-09 | **QA approval.** An agent PASS on a QA item is the approval, with no human click. "Requires human" becomes advisory and goes into a weekly digest. | me → agent | 1,818 approved vs 2 "needs work" since August, 0 since October. 548 of 818 recent approvals were bulk clicks on items the gate had already accepted. "I barely look into what's there and only check failing items." |
| 2026-11-17 | **Usage review.** Findings from anonymised usage data land without me as a gate: content defects go to the issue agent, and a switch to an existing widget that clearly fits goes to the rework lane. A new widget still comes to me. | widest of three autonomy levels offered | My reasoning in the ruling: time spent where the product meets real use is worth most, "a self-improving product". |
| 2026-11-23 | **GLM-5.4 re-run.** Same 7 tasks, same 48 authoring cases, same reviewer test. GLM-5.4 is better on every quality axis but slower and runs a third as many sessions in parallel. No default GLM model any more: the caller picks per task. | re-evaluated | Blind judges rate GLM-5.4 at or above Opus 5.5 on specified code. Opus stays ahead on child-facing text (30–18 and 34–12). Review and walking are unchanged: not GLM. |
| 2026-11-28 / 2026-11-30 | **Picture selection, back toward me.** Science scenes are now generated as several candidates; an Opus round rejects and pre-picks, and I pick. The picture-inspection method is rewritten around "check what the picture advertises". | agent → me | I failed 7 of 14 klasa-4 scenes and 13 klasa-2 pictures that our own check had passed. |

## What the timeline does not show

Most rulings are not about autonomy. In the 2026-11-09 audit, 58% of October–November rulings were one-screen picks (a label, a layout, which of four drawings). Policy rulings are the minority that bind every later session.

The ratio matters. Picks are where my taste is irreplaceable and cheap to give: a decision page, a click, a pasted answer. Policies are where I try to make myself unnecessary for a whole class of future questions.

The process also gets pruned. On 2026-11-09 I measured the overhead the process itself was creating ([examples/11](../examples/11-process-diet-programme.md)):

- 92 of the last 300 merged PRs were agent-memory PRs.
- About 40–48% of issues were generated by the process itself.
- A label rename touched 100 files when about 10 carried the change.

Twelve rulings that day cut it back. The three principles were "one home per fact", "things retire" and "trust the automation already trusted".
