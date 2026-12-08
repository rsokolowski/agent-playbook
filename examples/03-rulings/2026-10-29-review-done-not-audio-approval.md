---
id: 2026-10-29-review-done-not-audio-approval
date: 2026-10-29
status: active
kind: policy
scope: [audio, review]
source: chat
ruling: Marking a case DONE in /admin/review approves its content and look only, never its audio: every clip is approved by default and the owner rules by ear on Whisper mismatches only (qa.owner_verdict).
amends: [2026-08-17-publish-whisper-ok-clips]
---

Owner in chat, 2026-10-29, while asking for the review panel uplift: "audio approval thing is obsolete. all audio is approved by default and I review only whisper mismatches (there are none)."

This narrows `2026-08-17-publish-whisper-ok-clips`, which still let a per-case DONE vouch for a mismatch clip. The review screen therefore opens its frames muted (spec `docs/superpowers/specs/2026-10-29-review-panel-uplift-design.md` §1), and docs that say DONE approves audio are corrected.

Not changed: `backend/scripts/publish_audio_manifest.py` still honours a DONE dated after a mismatch clip as one of its gates (with `generate_tts.py export-verdicts`). With no mismatches open the path is inert; removing it is a separate change to the prod publish pipeline.
