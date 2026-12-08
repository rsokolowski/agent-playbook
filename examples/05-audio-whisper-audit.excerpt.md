<!-- EXCERPT: source `docs/AUDIO_TTS_DESIGN.md` (5,146 lines) in the private Umiesz repo, as of 2026-12-06. Kept: the start of the "Audit" section (lines 3345-3520): the Whisper round-trip tier, why large-v3, the flip-rate method, the escalation order, and how Whisper hears a clip. Cut: everything else in the design doc. Hostnames, token paths and bucket names redacted. -->

### Audit — "means to audit everything easily"

Three tiers, so that human minutes go only where machines can't vouch:

1. **Automated round-trip (100% of clips):** `generate_tts.py qa` +
   `tts_qa.py` — every generated clip goes through speech-to-text
   (Whisper large-v3, `pl`, on the shared service of „Engine" below); the
   transcript is diffed (case-folded, punctuation-stripped, tag words removed,
   **and any digits Whisper wrote back as figures expanded to Polish words via
   `content.speakable_author.number_words`**, so „8" vs „osiem" is not a
   mismatch) against the expected text, with a similarity threshold of
   **0.85**. Result stored per clip in the ledger:
   `qa: {status: ok|mismatch, transcript, distance, model, compute}`. The tool
   runs wherever the operator does — the owner's desktop or laptop, a dev box,
   or (since 2026-09-19) the issue-agent guest on the home GPU server — and no box needs
   a GPU or a local model: every transcription goes to the shared service.

   #### Engine — the shared gpu-services API (since 2026-10-10)

   Decision `2026-10-10-gpu-services-shared`, runbook `docs/GPU_SERVICES.md`:
   `tts_qa.transcribe` sends each clip to `POST /v1/audio/transcriptions` on
   `<gpu-service-host>` through the vendored `gpu_client.py`. There is no local
   faster-whisper, no `--model`, `--device` or `--compute-type`, and no
   `TTS_QA_DEVICE` / `TTS_QA_COMPUTE_TYPE`.

   * The run needs `GPU_API_URL`, `GPU_API_CLIENT_ID` and
     `GPU_API_CLIENT_SECRET` (token file `<gpu-token-file>` on the
     GPU-server) and exits before the first clip, naming what is missing.
   * The model is the service's. At startup the run reads `GET /v1/health` and
     prints `whisper: gpu-svc:<engine>:<device> model=<model> workers=<N>`
     (today `gpu-svc:fw:cuda model=large-v3`, faster-whisper on the RTX
     3090; OpenVINO on the Arc Pro B70 until 2026-10-11). A transcription answered by a different model or engine than the
     banner's is never recorded (it stops a `qa` pass), so one pass never
     mixes them. Five service errors in a row stop the pass, and `qa` /
     `generate --with-qa` exit 1 whenever a clip was not judged.
   * Every verdict is stamped `qa.model` (the model the service reported) and
     `qa.compute: "gpu-svc:<engine>:<device>"`. Older records carry the local
     engine they were made on (`"cpu:int8"`, `"cuda:int8_float16"`); a record
     without the key reads as `"cpu:int8"`, which is historically true.
   * `--workers` / `--qa-workers` (default 4) are concurrent requests; the
     service queues them and the client retries a busy `503` / full-queue `429`.
   * History: from 2026-08-21 to 2026-10-10 Whisper ran locally through
     faster-whisper, `medium` on a CPU and `large-v3` on a CUDA card, with the
     compute type derived from the card (never `float16` by reflex; int8 on
     the P40) — decision `2026-08-21-whisper-model-follows-device`, plan
     `docs/superpowers/specs/2026-08-21-gpu-whisper-qa-plan.md`. Measured
     then on an RTX 3090 (`medium`): 3.99 s/clip CPU int8 → 0.93 s/clip CUDA.

   **The transcriber is `large-v3`, never `small`, and the reason is what a
   false mismatch costs — not review comfort** (`small` → `medium` on
   2026-08-21 after the grade-2 batch, `large-v3` on a card the same day, the
   only model since the shared service). Today a `mismatch` buys nothing (`stable.rescues: []` since
   2026-09-28): it sends the line to the owner's review queue, and prod does
   not publish an unapproved mismatch, so **the child hears nothing for that
   line (and sees no speaker) until the owner rules**. A weak transcriber therefore spends
   the owner's attention and takes real clips off the air. *Dated history of
   why the rule was first set:* until 2026-09-28 this tier was wired to a
   purchase — a `mismatch` made `generate_tts.py` buy a **turbo** re-say, and a
   turbo take that then passed became the serving audio in place of the
   `eleven_v3` take (owner ruling #208: v3 sounds materially better, turbo is
   a rescue only), so a false mismatch downgraded what children heard and
   paid ElevenLabs to do it. Measured on the grade-2 batch, run at `small`:

   | | |
   |---|---|
   | false mismatches | ~124 of 8525 records |
   | turbo fallbacks bought chasing them | 195 (real credits, clips never wrong) |
   | clips left serving turbo | 91 |
   | swaps later reversed by `restore-v3` as wrongful | 54 |
   | survivors cleared by re-running at `medium` | 9 of 12 (incl. two the owner flagged by ear: expected `654033`, heard `654336` / `654303`) |

   A turbo or `medium` verdict never overrides a `large-v3` one:
   `qa --recheck-mismatches` skips a mismatch whose stored `qa.model` outranks
   the model the service serves (`small < medium < large-v3-turbo <
   large-v3`; an absent model ranks weakest, so old ledgers stay re-checkable).

   **How `large-v3` was chosen (history, 2026-08-21).** The same argument that moved `small` → `medium` keeps pulling
   upwards: a transcriber that mishears costs credits and downgrades the serving
   audio, so a better one pays for itself. But the deciding number is *not* how
   many survivors a bigger model fixes — it is **how many clips that are `ok`
   today it flips to `mismatch`**, because every invented mismatch refills the
   owner's queue and buys another turbo take. A model that hears this corpus
   *differently* is not automatically one that hears it *better*.

   That flip rate is a property of the model rather than of the box; the owner
   settled `large-v3` on 2026-08-21 without waiting for it. „Device-independent" only to first order, though: the
   *engine* (device + compute type) changes the quantization and therefore the
   transcripts, and a distance near the 0.85 threshold can flip on that alone —
   which is why `run` records its engine as `compute` in the run JSON, prints it
   as a `report` column, and why a candidate and its control must share
   an engine as strictly as they share a sample (the service's B70/OpenVINO and
   3090/faster-whisper engines are two engines). The harness is
   committed: **`backend/scripts/assets/tts_qa_bench.py`** — `sample` draws a
   stratified, seed-pinned set of currently-`ok` records (per slug × clip-length
   bucket, with a floor on the long digit-list prompts where both real and false
   mismatches concentrate) plus the clips still in the owner's queue as probes;
   `run` re-transcribes them on the shared service, recording the model and
   engine it reports, and re-judges with `tts_qa.judge` at
   the pipeline's own threshold; `report` puts the runs side by side. Two rules
   make its numbers mean anything: run every candidate against **the same sample
   file**, and run a control in the same session — the ledger's stored `ok`
   verdicts were made by a *mix* of models, so a candidate's real flip rate is
   its own minus the control's. Since the service serves one model at a time,
   a candidate run means the owner pointing the worker at the candidate's
   weights for the run (gpu-services README, „Moving a worker").

   What was measured on CPU before the work moved (**partial — three clips, no
   flip rate**): `large-v3-turbo` int8 is **~2.0 GB resident, the same as
   `medium`** (a "large" encoder with a four-layer decoder), and ~1.3× slower
   per clip (46.2 s vs 35.8 s wall for the same three, one worker). On the two
   survivors from the owner's page it split: the `506824` list came back with
   **every** number right (`530024`, `520084` — the two `medium` mis-heard),
   distance 0.0, so that clip was a transcription artefact and not a lector
   error; the `508176` list came back **worse** — turbo gave up after „Po kolei
   rosnąco." and the duration-resume recovered only a tail, inventing `549849`
   for `529849`. That single observation is the whole reason the flip-rate run
   is mandatory rather than a formality: turbo's failure mode on this corpus is
   *dropping* long content, which is exactly the shape `transcribe`'s resume
   exists to paper over and exactly the shape that manufactures false
   mismatches. `large-v3` was not measured at all.

   **Escalation order on a mismatch — cheapest first, the owner's ear last:**
   `qa --rescore` (free, re-judges stored transcripts, no Whisper run) →
   `qa --recheck-mismatches` (free, buys nothing; large-v3 re-opens every
   older verdict) → `restore-v3` for anything a cleared mismatch had displaced → only
   then `review-page`. Owner attention is the scarcest resource in this
   pipeline; a transcriber artefact must never consume it.

   #### How Whisper hears a clip — lead-in silence and a second opinion (2026-09-22)

   The 2026-09-22 review queue held 262 live turbo rescues, and the owner's
   ear said the displaced eleven_v3 takes were fine: the rescues had been
   bought for what Whisper does to THIS corpus's clips, not for what the
   lector said. Two properties of the clips drive it. They start on the first
   phoneme and end on the last, and Whisper — trained on captioned video that
   never does — misreads an abrupt start as a numeral („27x" for „siedem
   iks", „1750" for „siedemset pięćdziesiąt", „150%" for „pięćdziesiąt
   procent") and fills an abrupt end with a caption's sign-off („Dzięki za
   oglądanie", „Do zobaczenia w kolejnych odcinkach", „Wszelkie prawa
   zastrzeżone"; a one-word clip can come back as NOTHING but the sign-off).
   And 174 of the 262 were one- or two-word tiles: on 0.6 s of audio the
   language model outweighs the ears, and an isolated adjective gets whatever
   ending the model likes („Pyszne" for „pyszny", „Trudne" for „trudny").
   Measured over those 262 v3 takes, `large-v3` on the RTX 3090:

   | how the clip was heard | v3 takes read correctly |
   |---|---|
   | the raw file (the pipeline until now) | 81 |
   | with 1 s of silence before and after | **128** |
   | + the 3× repeat second opinion for short clips | **162** |

   So `tts_qa.transcribe` now hears every clip with `LEAD_IN_SECONDS` /
   `LEAD_OUT_SECONDS` of silence around it (`_padded_copy`, one ffmpeg call;
   without ffmpeg the raw file, as before; the padded file is what is
   uploaded). A clip no longer than `SHORT_CLIP_SECONDS`
   that still fails is heard again by `transcribe_repeated`: the clip played
   `REPEAT_TAKES` times with a gap, transcribed as one file (with
   `condition_on_previous_text` off; the OpenVINO engine reports it in
   `ignored_options`, which is harmless here: the option only carries text
   across 30 s windows and a repeat of a ≤ 3 s clip is one window), split at
   the punctuation Whisper puts
   between the plays, and the reading a MAJORITY of plays agree on is judged
   — Whisper's own consensus, judged by the same `judge`; a transcript where
   the plays disagree is no opinion at all. `judge_heard` is that pairing
   (`hear` = `transcribe` + `judge_heard`); the QA pass, the turbo-fallback
   judgement and `restore-v3 --retranscribe` all go through it. A verdict the
   second opinion decided carries `first_transcript` and
   `second_opinion: "repeat3"`; one it did not decide keeps the first
   transcript, the more readable of the two for the owner's page. The bar is
   not lowered by asking twice — the repeat has to reach a majority of its own
   plays before it is judged — Whisper just gets enough audio to use its ears.
   A first hearing failed with `reason: "repeat"` gets no second opinion
   (2026-10-03, #2656): three plays of a doubled take („mucha, mucha") are six
   copies of the word, which the majority reads as one, so the repeat cleared
   two v4 Turbo takes that said the word twice.


[... rest of the Audit section and the design doc cut ...]
