# 03 — Audio: a state-of-the-art TTS model still needs a pipeline around it

Children in klasy 1–3 often cannot read the task yet, so every speakable text in a voiced course has a pre-generated clip from a professional voice (ElevenLabs). Browser speech is not an acceptable fallback (ruling of 2026-09-19: every voiced course ships with 100% clip coverage, enforced by a CI gate).

That is tens of thousands of clips: the older eleven_v3 corpus alone is about 68,000 ledger records. They cover Polish letter names, syllables, maths notation, dates and Roman numerals. Even an excellent TTS model gets a small share of those wrong. A small share of tens of thousands is far too many for a human to listen to.

## Pipeline

1. **Authored speakable text is the source of truth.** Every visible element has its spoken form in the case JSON, which is validator-gated and marked stale when the text changes (2026-08-08). Nothing is derived from the screen at runtime.
2. **Buy once, at the last quiet point.** Clips are content-addressed on their text, so any edit re-buys the clip. A course's audio is bought only after the art pass, the final child-QA wave and the combined-diff review have landed (2026-09-08).

   Credits are not a gate: "I top up elevenlabs and you should not worry about credits." A dry run is a content-leak check, not a budget question for me.
3. **Synthesis** with a per-persona voice and model, with a wire prefix that fixes the accent (below). Every clip is loudness-normalised: −16 LUFS for teacher voices, −19 for the mascot (2026-10-06).
4. **Whisper round-trip on 100% of clips** ([examples/05](../examples/05-audio-whisper-audit.excerpt.md)). Whisper large-v3 runs on the self-hosted GPU service. The transcript is normalised and diffed against the expected text with a 0.85 similarity threshold.

   Normalising here means case-folding, stripping punctuation and tag words, expanding digits Whisper wrote as figures into Polish words, and folding dates and Roman numerals. That normaliser is now at version 24. Each version is a dated, documented change to what the comparison forgives. Several came from my rulings on a listening page, such as counting a heard "XXI" as matching "dwudziesty pierwszy" ("twenty-first").
5. **Automatic repair for known failure shapes.** A doubled word gets exactly one fresh take, re-checked at once; a still-doubled one goes to my page (2026-10-22).
6. **My ear, last, on mismatches only.** The order is cheapest first: free re-score of stored transcripts → free re-check with the strongest model → restore any displaced take → only then a listening page for me.
7. **Publish.** Clips live in a cloud bucket, verdicts travel with them, and the next deploy picks them up. A coverage gate (`check_audio_coverage.py`) fails CI if a voiced course is missing a clip.

## How the human gate shrank

| Date | Rule |
|---|---|
| 2026-08-07 | Every clip needs an explicit per-case approval on a staging review page before a child hears it. (The page was never built.) |
| 2026-08-13 | No separate page: marking a case "done" in the admin review panel approves content, rendering and audio together. |
| 2026-08-17 | A clip whose Whisper round-trip is ok is published without any human step. "The owner's human gate is spent on Whisper mismatches only." The agent never approves a mismatch itself. |
| 2026-10-29 | "audio approval thing is obsolete. all audio is approved by default and I review only whisper mismatches (there are none)." The review panel opens muted; "done" approves content and look only ([ruling](../examples/03-rulings/2026-10-29-review-done-not-audio-approval.md)). |
| 2026-11-09 | QA items that asked a human to "listen to the clip" (about 121 of 222 asks in a month) stop asking. Audio questions go to the audio gate (Whisper plus my ear on mismatches). |

## Failure modes found and the rule each produced

Every row was found in production data or on a listening page, and each produced a rule in the design doc's quirk→rule table.

| Failure | Measured | Rule |
|---|---|---|
| A lone letter or syllable comes out with an English or Spanish accent | Untagged v4 takes: "er", "ceha el e pe" | Send each line with a `[Polish]` wire prefix, set per voice, never typed by authors. `language_code: "pl"` alone did not fix it. |
| The first prefix wording made the model say the opening word twice ("Tak, tak…", roughly "Yes, yes…") | `[Polish accent]`: 24 of 39 test takes, 67 of 1,185 production clips; `[Polish]`: 0 of 16 | Changed the wording the next day; doubled clips re-bought. Whisper comparison now labels a doubled unit `reason: repeat`. |
| Two model families in one session play at different volumes | v4 Turbo 2–5 LU quieter than v3 in the same voice | Loudness normalisation for every clip, targets chosen by me on a worst-case listening page. |
| Very short strings come back empty or unreadable | Letter tiles "e", "el", "i", "w" in the teacher voice, on retry too | Spoken-form maps (the linguists' register of letter names). |
| Whisper misreads a clip that starts on the first phoneme | 262 "rescue" takes had been bought for clips my ear said were fine | 1 s of silence padding plus a 3× repeat as a second opinion. |
| Whisper gives up on long number lists | Turbo dropped the tail of a list and invented a number | Detect when the last segment ends early, cut the rest off and transcribe it on its own. |
| Which ElevenLabs model | Blind A/B/C on 33 lines: the v4 family won 20, including every maths-notation line | v4 Turbo for new lines (2026-09-28); v3 corpus kept; the old "turbo rescue" path switched off and its 308 live rescues re-bought. |

## The false-positive lesson

The most useful thing this pipeline taught me is that **the cost of a check is set by its false positives, not its catches.**

Until 2026-09-28 a Whisper mismatch automatically bought a re-take on a cheaper, worse-sounding model, and if that take passed it replaced the original. Running Whisper `small` on the klasa-2 batch gave:

| | |
|---|---|
| false mismatches | ~124 of 8,525 records |
| cheaper fallbacks bought chasing them | 195, all for clips that were never wrong |
| clips left serving the worse audio | 91 |
| swaps later reversed as wrongful | 54 |

A weak transcriber was paying to make children hear worse audio. Today a mismatch buys nothing; it takes the line off the air until I rule. So a false mismatch now costs my attention and leaves a child without a clip. That is why:

- **The transcriber is large-v3, never `small`**, and a weaker model's verdict never overrides a stronger one's. Every verdict is stamped with the model and engine that made it, and a pass never mixes them.
- **A new transcriber is judged by its flip rate:** how many clips that pass today it would turn into mismatches. Catching more true errors is not the measure. The bench ([examples/05-tts_qa_bench.py](../examples/05-tts_qa_bench.py)) draws a seed-pinned, stratified sample of currently-ok clips plus the clips in my queue. It runs every candidate on the same sample and runs a control in the same session, because the stored verdicts were made by a mix of models.
- **Escalation is ordered cheapest first**, with my ear last.

The same shape shows up elsewhere in this repo. A gate that cries wolf costs the scarce resource, which is my attention, and teaches everyone to click through.
