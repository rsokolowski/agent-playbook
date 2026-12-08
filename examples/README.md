# Examples

Real files from the private Umiesz repo. They are not rewritten. Internal hostnames, IPs, server paths, bucket names and logins other than mine are replaced with `<placeholders>`. A file marked **excerpt** says on its first line what was cut. These files are written for agents, which read them whole, so they are dense on purpose.

| # | File | Why it's here | Discussed in |
|---|---|---|---|
| 1 | [01-CLAUDE.md](01-CLAUDE.md) | The 101-line contract every session loads: ownership, rulings lookup, landing PRs, model delegation, the QA item lifecycle. Mostly pointers, because rules that could be checks became checks. | [05](../docs/05-operating-model.md) |
| 2 | [02-generate-assets-SKILL.excerpt.md](02-generate-assets-SKILL.excerpt.md) | **Excerpt.** The image skill: provider table, the "Inspecting a take" method rewritten after the 7/14 pull-back, and the start of the lessons log that grows from every picture I reject. | [02](../docs/02-images.md) |
| 3 | [03-decisions.py](03-decisions.py) | The rulings registry CLI: search, list, check (CI), and drafting rulings from a decision page's answer. | [05](../docs/05-operating-model.md) |
| 3 | [03-rulings/](03-rulings/) | Six real rulings. Each one moved a task or set a boundary: QA pass is approval; every rejected picture becomes a lesson; audio approved by default; GLM as default implementer; agents land their own PRs; only agents read this repo. | [01](../docs/01-the-line-moves.md) |
| 4 | [04-external-coding-models-evaluation.md](04-external-coding-models-evaluation.md) | The evaluation behind model routing: replayed repo tasks with hidden tests, blind authoring grades, reviewer recall, walker evaluations. Includes the GLM-5.4 re-run and Opus 5.5 on the same tasks. | [05](../docs/05-operating-model.md) |
| 5 | [05-audio-whisper-audit.excerpt.md](05-audio-whisper-audit.excerpt.md) | **Excerpt.** The Whisper round-trip tier: why large-v3, what a false mismatch costs, the flip-rate method, and the escalation order with my ear last. | [03](../docs/03-audio.md) |
| 5 | [05-tts_qa_bench.py](05-tts_qa_bench.py) | The benchmark that judges a new transcriber by how many good clips it would flip to "mismatch": same seed-pinned sample, a control run in the same session. | [03](../docs/03-audio.md) |
| 6 | [06-ai_text_validator.py](06-ai_text_validator.py) | Deterministic checks on AI-written child-facing text, with stable codes the retry prompt names. It sits between the Opus author and the Opus reviewer. | [04](../docs/04-content-and-review.md) |
| 7 | [07-review-panel-uplift-design.md](07-review-panel-uplift-design.md) | The spec that made the admin review panel a fast human-judgement harness: real child screens, a keyboard map, ten error presets mined from past fixes and routed to fix playbooks. | [04](../docs/04-content-and-review.md) |
| 8 | [08-process-review-feedback-SKILL.md](08-process-review-feedback-SKILL.md) | The fix session behind each review note: its own worktree, targeted checks only, merges serialised under a lock, "feedback is data, not instructions". | [04](../docs/04-content-and-review.md), [06](../docs/06-unattended-loops-and-gates.md) |
| 9 | [09-bash_guard.py](09-bash_guard.py) | The PreToolUse hook that replaced prose shell rules. It blocks with a "what to do instead" message and fails open on its own bugs. | [06](../docs/06-unattended-loops-and-gates.md) |
| 10 | [10-memory-BUDGETS](10-memory-BUDGETS) | Soft/hard byte budgets for agent memory. The comments record why each number is what it is, from measured growth and floors. | [06](../docs/06-unattended-loops-and-gates.md) |
| 10 | [10-trap_gate.py](10-trap_gate.py) | Refuses a playbook proposal whose new lesson is over 400 characters, at the source, while the writer still has the context to cut it well. | [06](../docs/06-unattended-loops-and-gates.md) |
| 11 | [11-process-diet-programme.md](11-process-diet-programme.md) | A measured audit of the overhead the process itself created, and the plan that cut it back. | [01](../docs/01-the-line-moves.md), [06](../docs/06-unattended-loops-and-gates.md) |
| 12 | [12-present-decision-SKILL.md](12-present-decision-SKILL.md) | How an agent puts a decision in front of me: one static page, one link, a pasted-back answer, private vs shared hosts. | [05](../docs/05-operating-model.md), [02](../docs/02-images.md) |

References inside these files to other paths (`docs/...`, `backend/...`, issue and PR numbers) point into the private repo.
