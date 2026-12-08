---
id: 2026-10-03-agent-only-repo
date: 2026-10-03
status: active
kind: policy
scope: [process, docs, tooling]
source: chat
ruling: Only agents read this repo's code and docs; the owner reads decision pages and the app. Optimise artifacts for agents: enforce rules with hooks and tests instead of prose, record owner rulings in docs/decisions/, and keep docs to current state, not narrative.
enforced_by: [.claude/hooks/bash_guard.py, scripts/decisions.py]
---
The owner confirmed on 2026-10-03 that no human reads the code or docs and that most questions are settled through decision pages. Consequences: an instruction-file rule that could be a check becomes a check and the prose shrinks to a pointer; a ruling lives in exactly one decision file; incident history lives in git, not in the doc an agent loads.
