---
id: 2026-11-09-qa-agent-pass-is-approval
date: 2026-11-09
status: active
kind: policy
scope: [qa, process]
source: chat
ruling: A QA item is approved when the validator records a gate-eligible PASS at its revision: its issue closes with no human click, and the bulk approve-agent-passes step is removed. A human verdict stays possible but is never required.
---

Context: the process audit of 2026-11-09, after rename PR #4908 touched 100 files where about 10 carried the change (findings in the session that recorded this; programme plan `docs/superpowers/specs/2026-11-09-process-diet-programme.md`).

Owner in chat, 2026-11-09, on the QA proposals: "All sounds good." The owner had said: "the process is mostly automated and I barely look into what's there and only check failing items."

Evidence (staging DB, read-only): all 1432 items were human-APPROVED at their revision; 1818 APPROVED against 2 NEEDS_WORK since August and none since October; 548 of 818 approvals since 2026-10-09 were bulk clicks on items the gate (`deploy/qa_gate.py`) already accepted, buying only the issue closure.

The gate's bar is unchanged: PASSED at the file's revision with confidence at or above `QA_GATE_AGENT_MIN_CONFIDENCE`. Implemented by the QA track of the programme plan.
