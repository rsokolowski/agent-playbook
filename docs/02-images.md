# 02 — Images: the whole art pipeline on a self-hosted model, with a growing lessons log

Every exercise card, scene, sticker and diagram in Umiesz is a picture a child looks at to answer a question. A picture that "says" the wrong thing is a content bug, not a style problem. That is why this pipeline keeps a human at the last step even as more of it runs unattended.

## Scale

Since 2026-10-13 every new picture in Umiesz is drawn by a self-hosted Qwen-Image-2.1 on a home GPU server. Counted from the committed batch specs (`backend/scripts/assets/*.yaml`, December 2026):

| Provider | Batch specs | Pictures specified | Takes generated |
|---|---|---|---|
| **Qwen-Image (self-hosted)** | **199** | **2,636** | **7,689** |
| Recraft (Jul–Oct) | 35 | 1,132 | 2,608 |
| Gemini (Jul–Oct) | 25 | 753 | 868 |

That is about 2.9 takes per Qwen picture: overgeneration for a pick, which free local inference makes affordable. The pictures cover hub card art for every course, in-exercise pictures and answer tiles, science scenes children tap on, stickers, lesson illustrations, recurring cast portraits per grade, icons and the mascot. Not every specified picture shipped (some were redrawn or replaced), so read the counts as the pipeline's throughput, not as the live asset count.

Human review stays the last step, and it is fast because the agents prepare it. In one klasa-2 pass I cleared 221 pictures: 171 kept, 35 swapped for another take, 15 sent back for a redraw.

The same GPU service also runs one live product feature. **Photo avatars** let a parent in an allow-listed family turn a cropped photo into two house-style avatar candidates in about half a minute. Prod calls the service only while a health check passes and otherwise shows the option as unavailable. The photo is never stored, on prod or on the GPU host. Requests are capped per family per day.

## Evolution

| Date | Change | Why |
|---|---|---|
| 2026-07-25/27 | Research and the first decision: Gemini 3 Pro Image ($0.134/image) for the mascot, a $0.04 model (Imagen 4 or Recraft V3) for general art. Grok Imagine evaluated and rejected the same day. | The research doc found the dollar cost small: $25–$300 for a whole illustration set. "The cost is engineering time and content QA, not dollars… Style consistency is the actual hard problem." |
| 2026-07-27 | Batch CLI and skill: YAML specs, a hash cache (re-runs are free), a mandatory `--dry-run` that prints count and cost, and an HTML review grid. | Agents can run batches; I look at a grid. |
| 2026-08-20 | Recraft V4.1 added as a second generation next to V3, not a replacement. | Measured on shipped prompts: V4.1 vector beats V3, but V4.1 raster rejects the style parameter the whole card look depends on. |
| 2026-09-07 | Decision pages: one static page per choice. I click through the options and paste a block back into chat. | Agents kept needing a visual choice that terminal text cannot carry; until then they built one-off HTML previews ([examples/12](../examples/12-present-decision-SKILL.md)). |
| 2026-09-21 | Qwen-Image-2.1 (open weights) running on my desktop GPU, **hand-driven only**. A ruling forbids agents to put it in any pipeline. | Trial. 8 of 8 mascot re-poses kept the character exactly, a job Gemini did at $0.134 an image. Qwen becomes the mascot provider. |
| 2026-09-21 | Probes v3/v4 against Gemini on the klasa 4–6 art register: acceptable cards 2/12 at cfg 1, 6/12 at cfg 3, 7/12 at cfg 4. Verdict: "not a first-try Gemini replacement… usable as a free candidate source with 3–4× overgeneration and a human pick (~6 GPU-minutes per card, an overnight run for a 75-card course)." | Measured, not assumed. An earlier style-lock probe was thrown out as an invalid comparison (wrong prompts, wrong references) and re-run properly. |
| 2026-09-23 → 30 | Art campaigns for klasa 1 and 2 on Qwen, each written up as lessons. | |
| 2026-10-10 | Qwen-Image and Whisper move to a shared GPU service on a home server (one RTX 3090), behind an authenticated API. Agents and course sessions run batches themselves; no more desktop hand-off. | My instruction: "From now on all Whisper and Qwen-Image should go via the shared service." |
| 2026-10-11 | Ruling: every human-ruled picture defect becomes a lesson in the skill ([`2026-10-11-art-defect-lessons`](../examples/03-rulings/2026-10-11-art-defect-lessons.md)). | My words: "whenever defects in drawings are detected and ruled by human include lessons learned for future to avoid the pitfalls of the model." |
| 2026-10-13 | All new pictures, hub card art included, are drawn with Qwen on the shared service. Gemini and Recraft are no longer providers for new work. | Asked about a ~$0.80 Gemini line on a checkpoint: "note that we draw all pictures using GPU service." |
| 2026-11-27/28 | A cast registry for recurring characters (five children, mum and dad, each with a look per grade). The batch tool refuses a prompt that names a cast member it does not list. An audit of 251 shipped pictures found 43 off the approved look; 39 were redrawn. | Hand-written character descriptions drifted. A registry plus a refusal in the tool beats a rule in prose. |
| 2026-11-28/30 | **Pull-back.** Science scenes get several candidates, an Opus pre-pick and my pick. The inspection method is rewritten. | See below. |

What actually moved me off the paid APIs was less the per-image price ($0.04–$0.134 down to $0) than what free generation made possible:

- overgenerate 3–4× and pick;
- edit with reference images;
- get real RGBA output;
- never stop a batch because a balance ran out (that had happened with Recraft).

## The self-improving lessons log

The skill an agent reads before writing any image batch ([examples/02](../examples/02-generate-assets-SKILL.excerpt.md)) has a section called "Lessons log (human-ruled defects)". The rule:

- When I reject a take, ask for a redo or pick against the agent's recommendation, the PR that acts on it adds or refines an entry.
- Each entry is symptom → cause → what avoids it, at most ~400 characters, with the date and the page.
- A refinement edits the existing entry rather than appending a new one.

Agents write the lessons. The judgement that triggers each one is always mine. As of December 2026 the log has 87 entries; the skill file has had 28 commits. Typical entries:

- **"Countable parts come out miscounted."** A lily with 7 anthers. Count the parts that have a real number and say "exactly six" in the prompt.
- **"Sparse object subjects summon onlookers."** A pipe junction grew people in 6 of 6 takes even with people words in the negative prompt. Hands-only compositions or a close view fixed it: 2 of 106 redraw takes had a stray person.
- **"A redraw needs a new subject, not a new take."** Three takes of the same idea were all answered "none". Three different subjects were answered at once.

Longer campaign write-ups (probe tables, cfg settings, what each model ignores) live in a separate runbook that the skill points to.

## The human pick, and the 7/14 pull-back

The flow for any picture that has to show something:

1. A batch spec (YAML) is written. A cast member must be declared, and the tool refuses otherwise.
2. Qwen generates N takes per idea.
3. An Opus inspector reads each take.
4. A decision page shows the options with a recommendation.
5. I pick (or answer "none").
6. The keeper is placed. Any defect I ruled on becomes a lesson.

On 2026-11-30 I reviewed klasa-4 science scenes and klasa-2 pictures that had passed step 3. I failed 7 of 14 scenes and 13 pictures and photos. The pictures had passed their prompts' must / must-not lines and still said the wrong thing: "far" drawn at arm's length, a safe act happening on a cycle path, eggs that read as dots at phone size.

The response had two parts:

- **A rewritten inspection method** ("Inspecting a take", in the same skill):
  - list everything the picture advertises before looking;
  - describe it blind;
  - check every place, object and spatial claim;
  - judge the claim, not only the answer;
  - view at the served size;
  - tell a text defect from an art defect.

  It ends with a ranked list of the most common mistakes, each marked if our own first check had missed it.
- **More of me, not less, for that course:** "several Qwen candidates per scene; an Opus round rejects the defective ones and pre-picks, and the owner picks the keepers" (ruling of 2026-11-28, which narrowed an earlier one-image-per-scene rule).

The skill also records that a blind Opus-vs-Fable comparison on those scenes found no gain from the other model. So the fix was the method, not the inspector model.

## What is automated, what is mine

| Step | Who |
|---|---|
| Writing batch specs, choosing prompt patterns from the lessons log | agent |
| Generation, caching, cost dry-run, placement, trimming | agent and tools |
| Refusing an undeclared cast member, a missing grade, text in a prompt | the tool (hard fail) |
| First inspection, rejecting obvious defects, pre-picking | Opus |
| Choosing the keeper | me, on a decision page |
| Turning my verdict into a lesson | agent, in the same PR |
| Deciding a picture should not be generated at all (maps, road signs, real landmarks are sourced or drawn from data) | rule in the skill, from earlier verdicts |
