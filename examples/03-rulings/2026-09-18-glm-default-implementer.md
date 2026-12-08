---
id: 2026-09-18-glm-default-implementer
date: 2026-09-18
status: active
kind: policy
scope: [delegation, models, glm]
source: doc:docs/EXTERNAL_CODING_MODELS_EVALUATION_2026-09.md
ruling: GLM is the default implementer for specified work (reproducible bug, code from a spec or test, mechanical refactor, validator-backed draft); err on delegating too much. Every GLM output is reviewed by Opus before it lands.
---
A rejected GLM draft costs a fraction of an Opus lane. GLM never takes a QA walk, a review gate or child-facing maths authoring: as a reviewer it had 0.28 reject-recall, and diffs that passed every test still carried real defects. Briefs forbid modifying existing test files. Mechanics: `.claude/skills/delegate-to-glm/`.
