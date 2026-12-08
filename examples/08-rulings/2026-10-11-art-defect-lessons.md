---
id: 2026-10-11-art-defect-lessons
date: 2026-10-11
status: active
kind: policy
scope: [art, tooling, process]
source: chat
ruling: Every drawing defect a human rules on (a reject, a redo note, a pick against a take) is written up as a model lesson in the same PR: the pitfall, the prompt or setting that caused it and what avoids it, in the generate-assets skill's lessons log, so later batches avoid it.
---

Owner, chat 2026-10-11 (mascot pose and reveal-picture pick pages): "whenever defects in drawings are detected and ruled by human include lessons learned for future to avoid the pitfalls of the model."

Where: `.claude/skills/generate-assets/SKILL.md`, section "Lessons log (human-ruled defects)". One entry per pitfall, at most ~400 characters: the symptom the human ruled on, the cause, the fix, (date, page or PR). A refinement edits the existing entry. Long campaign write-ups stay in `docs/GPU_SERVICES.md` sections 5-7; the skill entry points there.
