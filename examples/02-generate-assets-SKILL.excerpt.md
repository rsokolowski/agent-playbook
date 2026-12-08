<!-- EXCERPT: source `.claude/skills/generate-assets/SKILL.md` in the private Umiesz repo, as of 2026-12-01. Kept: header and rules (lines 1-73), "Inspecting a take" (102-219) and the first ~25 entries of the 87-entry lessons log (221-328). Cut: the provider runbook for the self-hosted GPU service (74-101), the remaining lessons and the SVG redraw workflow (329-812). Hostnames redacted. -->

---
name: generate-assets
description: Use when asked to generate images/art/logo/mascot/decorative assets for the app, run an image batch, or rebuild the asset review grid — batch CLI over Qwen-Image (shared gpu-services API, the provider for all new pictures and card art), plus legacy Gemini and Recraft, with hash-cache and cost dry-run.
---

# Generate Assets (images)

Batch image generation. Design: `docs/GRAPHICS_AND_VOICE_RESEARCH.md` §3+§5,
spec `docs/superpowers/specs/2026-07-27-image-generation-tooling-design.md`.

## How

    cd backend && source venv/bin/activate
    pip install -r requirements-assets.txt   # once: google-genai. Re-running `pip install -r requirements.txt` afterwards downgrades pydantic and breaks it — reinstall this file if so.
    python scripts/assets/generate_images.py scripts/assets/<batch>.yaml --dry-run   # ALWAYS first: shows image count + $ cost
    python scripts/assets/generate_images.py scripts/assets/<batch>.yaml --grid      # generate + review grid

Open `scripts/assets/output/<name>/index.html` to review.

## Rules

- **Always `--dry-run` first** and sanity-check the cost before a real run.
- Keys: `GPU_API_*` for Qwen (see below); `GEMINI_API_KEY`, `RECRAFT_API_KEY` in `backend/.env` (auto-loaded) for the legacy providers.
- Re-runs are free: unchanged entries are skipped via `manifest.json` hash-cache; `--force` regenerates; `--only id1,id2` limits scope.
- **Commit batch YAML specs; never commit `output/` binaries.** Keepers are manually copied to `frontend/public/`.
- **A named recurring character goes through the cast** (the five children, mama, tata). List it (`cast: [tomek]`) and name it in the prompt; never describe its hair and clothes by hand. The look and its sheet live in `backend/scripts/assets/cast.yaml` (sheets in `backend/scripts/assets/refs/cast/`); the CLI refuses a new picture whose prompt or id names a cast member it does not list (any form, any case). A namesake who is someone else (Adam Mickiewicz, Ali Baba) is declared with a reason: `not_cast: {adam: Adam Mickiewicz the poet}`. A child grows up with the grades (ruling `2026-11-27-recurring-characters-age-with-grade`): every new picture of a child names its `grade` (entry or batch; the CLI refuses one without), and a grade the child has no look for is refused (every child has an approved look for klasy 1–8; a new child gets its older looks progressed from its approved sheet and picked by the owner). To draw a scene from a child's sheet, write `canvas: <id>` (that member's sheet for the grade becomes `<image1>`), never the sheet's path. Rules: `docs/GPU_SERVICES.md` §3, "Recurring characters".
- Never put text/letters in prompts — wordmarks are live typography (see research doc §3, "never render Polish text").
- The audience is Polish children: prompts should draw on their everyday world (Polish landscapes and realia, plain coins without denominations) and avoid US/UK-coded props (yellow school buses, dollar signs, Halloween/Thanksgiving motifs).
- The Imagen 4 family is retired by Google (404 "no longer available to new users") — do not add it back.

## Which model

**New pictures, hub card art included, are drawn with `qwen-image` on the
shared gpu-services API** (ruling `2026-10-13-all-pictures-gpu-service`).
Gemini and Recraft are no longer card-art providers for new work. The card
recipe (band prefixes, entry fields, owner pick) is in
`docs/course-playbook/PHASE3B_CARD_ART.md` „New cards on Qwen-Image”. The
Gemini and Recraft rows below explain how already-shipped art was drawn.

| model | $/img | reach for it when |
|---|---|---|
| `gemini-flash-image` | 0.04 | default raster; returns JPEG |
| `gemini-3-pro-image` | 0.134 | **reference-driven work** with more than three references (`qwen-image` takes at most 3); for the mascot, `qwen-image` replaced it 2026-09-21 |
| `recraft-raster` (V3) | 0.04 | legacy card art (shipped Shell-A sets): warm children's-book illustration, style-locked via `digital_illustration` |
| `recraft-svg` (V3) | 0.08 | V3 vector |
| `recraft-v41-raster` | 0.035 | flat editorial/geometric raster — pictograms, UI spot art. **Not card art** |
| `recraft-v41-svg` | 0.08 | **best text-to-vector we have**: clean paths, flat solid fills, few nodes |
| `qwen-image` | 0.00 | **Qwen-Image-2.1 on the shared gpu-services API** (home GPU server) — **the mascot provider** (owner verdict 2026-09-21: 8/8 consistent re-poses off `brand/mascot-hello.png` as `<image1>`), RGBA output — **the provider for all new pictures and card art** (ruling `2026-10-13-all-pictures-gpu-service`). Needs the `GPU_API_*` env; see below |

Both Recraft generations stay selectable on purpose — V4.1 is a **different
aesthetic, not an upgrade**. Measured 2026-08-19 on six shipped card prompts and
six object silhouettes (`probe_card_models.py`, and an SVG-provider probe that has since left the tree):

- **V4.1 vector clearly beats V3 vector.** V3 draws etched, gradient-shaded
  engravings; V4.1 draws flat solid shapes that survive the house palette.
- **V4.1 raster loses on card art.** V4/V4.1 **reject the `style` parameter
  outright** (HTTP 400 `"Recraft V4.1 doesn't support style
  'digital_illustration'"`), so the style vocabulary that steers every card
  batch is gone and only prompt words remain — the result is flat editorial
  illustration where the brief says warm children's-book, and prompt fidelity
  drops (two heaps of apples merge into one; a ruled-line scroll loses its
  lines). **Do not re-bake `frontend/public/exercise-art/` on V4.1.**
- Recraft V4.1 always emits an **opaque full-canvas background plate** as its
  first path — strip it before shipping anything that must be transparent.
- Custom `style_id` references (train a style from your own images) are a **V3-only**
  Recraft feature, so "newer model" and "locked house style" are mutually
  exclusive at the vendor. **Not wired into this tooling at all** — `Entry` has
  no `style_id` field and `load_batch` ignores unknown keys, so putting one in a
  YAML entry is silently dropped and you pay for a default-style batch. Adding
  it means a spec field plus a `_recraft` body key, V3 entries only.
- V4.1 Pro (`recraftv4_1_pro`) is deliberately **not** wired up: it deepens the
  same aesthetic, rejects 1024×1024 (needs 2048×2048) and bills $0.21.


[... provider runbook for the self-hosted GPU service cut ...]

## Inspecting a take

Every agent that judges a picture meant to show something (a scene_tap
scene, an annotated diagram, a card, chip or strip, a photo, a lesson
illustration; drawn or sourced) works this way: an art lane before a
decision page, a course-pass reviewer, a second reader. Picture reads stay
Opus (ruling `2026-09-30-delegation-models`). A take can pass its prompt's
must / must-not lines and still say the wrong thing. In the 2026-11-30
owner reviews, 7 of 14 przyroda klasa-4 scenes and 13 przyroda klasa-2
pictures and photos failed after our own check had passed them.

**Method (every picture)**

1. **Before looking, list what the take advertises.** Build the checklist
   from its own brief, regions or labelled parts, labels, alt and stem.
   List every place (street, lane, pavement, cycle path, crossing, slope,
   shore, nest), every object, who does what to what, and every spatial
   claim (near, far, in front of, behind, on, in, away from). Name the
   **deciding feature** the task relies on: a leg count, the stage in a
   cycle, the material, the act a region claims.
2. **Describe the picture blind.** Without the overlay or the labels, write
   one line on what each person, animal and object does.
3. **Check each item: present, placed as claimed, realistic.** A missing,
   misplaced or unrealistic item is a defect even when no region marks it.
   - The place as a whole is plausible: would this layout exist in a Polish
     town or countryside? A bus stop stands at a road kerb, not by a river.
     A street has kerbs, a pavement and lanes that lead somewhere; a path
     has a start and an end; markings and crossings stand where they
     really would.
   - Things look as they do in Poland, the child's country: a socket has
     two round holes and an earth pin, not flat slots.
   - A pointing arm, gaze or lens ends on its target. A traced line that
     technically reaches the target still fails if it does not read so at
     a glance at the served size.
   - Facing and the leading foot match the claimed direction.
   - „Far”, „alone” and „apart” leave clear ground, and each figure belongs
     to its own group.
   - The ground and props under an act do not change it.
   - Scale and perspective fit depth, and objects are in scale with each
     other (a swallow against its nest).
   - Every object has a reason the child can see. A biologically correct
     but unexplained cabbage in a butterfly cycle is a defect.
4. **Judge the claim, not only the answer.** A part whose claim is not drawn
   is not OK even if its tak/nie still holds: a nie region labelled
   "points at the snake" whose arm points elsewhere is a defect. If a child
   could argue the other answer, the part is AMBIGUOUS.
5. **View at the served size, then zoomed:** 328 px for scene_tap, the
   card or chip size after the trim. The deciding feature must read at that
   size: countable legs, eggs that read as eggs. Zoom on hands, faces and
   the places where two shapes touch.
6. **Tell a text or design defect from an art defect.** Some claims no still
   picture can show: open vs close, put out vs take in, ownership („obcy
   pies”), intent, „a reservoir” rather than a lake. Neither can a tiny
   subject that no card can make legible. Change the text or the task, or
   drop the part; a redraw cannot fix it.
7. **Give verdicts:** OK / AMBIGUOUS / WRONG per part, and CLEAN / FIXABLE
   (a text change, a re-measure or one figure redrawn) / REJECT per take. A
   take is REJECT when a part reads as the opposite of its key or three
   parts are arguable. Recommend „none” rather than the least bad take.
   When unsure, get a second read from a fresh Opus reader working from this
   section, blind description first. A blind Opus-vs-Fable comparison on the
   klasa-4 scenes found no gain from the other model.

**Extra checks by picture type**

- **Scenes with tap regions:** measure the regions on the keeper, not on
  the prompt's plan. A tap on any figure must score its own region.
  Designing regions: rest each on a state a still shows (position,
  distance, what is held), not on a gaze, pointing or lens line, which
  failed three fix rounds; give safe figures ground of their own, since a
  safe figure on the hazard's lane reads as a hazard too.
- **Annotated diagrams:** every anchor sits on its part at 328 px. No two
  anchors point at parts a child could read as the same thing (korona vs
  liście).
- **Strips and ordered sets:** check every frame against the anchor take
  and against each other, not only against its own prompt. The subject,
  viewpoint and scale match, and a moving object keeps its direction and
  place. Independent text-to-image takes rarely match, and frames made by
  a series of edits drift from their anchor.
- **Cards and chips:** one large subject. A pale object needs a contrasting
  ground. Show a raw material at its source when the lesson is where it
  comes from.
- **Photos:** check identity against an authoritative source (the Commons
  category, official images), never the file name. The feature that tells
  the subject from its look-alike must survive the served crop. People
  follow the faces-and-skin rule (`2026-09-23-faces-and-skin`), in photos
  too (owner, 2026-11-30).
- **Not to be generated at all:** geography (maps, globes, views of the
  Earth, which put city lights over the ocean) is drawn from data or
  sourced. Official designs (Polish road signs, ISO 7010) are
  sourced, not drawn. Such a take should never reach an inspector.

**Most common mistakes**, most frequent first. Counted by picture across
the klasa-4 scenes and the klasa-2 pictures and photos (owner verdicts and
second reads). ✱ = mistakes our own first check missed.

1. Something not in the plan: an extra person or animal, a behaviour drawn
   twice, clutter, ✱ an object with no visible reason.
2. ✱ A place or spatial claim is not drawn: „far” at arm's length, a figure
   that reads as part of the next group, birds „in the nest” that are not
   in it.
3. ✱ The act or concept reads differently because of a prop or the setting:
   a cap with an adult bird is not „taking a chick”, a safe act happens on
   a cycle path, oil is shown in a barrel, not from the ground.
4. ✱ The deciding feature does not read at the served size: hidden legs,
   eggs that read as dots, a subject small in the frame.
5. ✱ The direction of movement reads as the opposite or as neutral.
6. A split picture: comic panels, or a second horizon or sky band.
7. ✱ A claim no still picture can show (step 6).
8. ✱ A place or object that is unrealistic or out of scale: a street with
   no kerb, a bird as big as its nest, a generated globe or road sign.
9. ✱ A pointing arm, gaze or lens misses its target.
10. A figure drawn wrong: a third hand, a bald child, a flat red face, the
    wrong skin tone, the wrong gender for an ungendered role („a hiker”
    drawn as a man under „turystka”).
11. ✱ The wrong identity, or strip frames that do not match: a landmark
    named from its file title, a look-alike cropped out, a moving object
    that changes direction between frames.

## Lessons log (human-ruled defects)

Standing rule (`2026-10-11-art-defect-lessons`): whenever a human rejects a
take, asks for a redo or picks against a take, the PR that acts on it adds or
refines an entry here: symptom → cause → what avoids it, ≤ ~400 chars, with
(date, page/PR). Read this list before writing any batch. Campaign write-ups
live in `docs/GPU_SERVICES.md` §5–7.

- **"A human eye from the front" draws a symmetrical almond.** The owner
  ruled the picked front eye "seems symmetrical, while an actual eye is not".
  Name one side's eye and spell out both corners: "a right eye, the inner
  corner on the left rounded and slightly lower with a small pink tear
  corner, the outer corner on the right pointed and slightly higher";
  `symmetrical almond shape, cartoon eye` in `negative_prompt` at cfg 4: 4/4
  asymmetric. (2026-10-27, painted-diagrams art page, painted_diagrams_v6)
- **Countable parts come out miscounted.** The picked lily had 7 anthers (a
  lily has 6), and the owner switched to a 6-anther take of the same batch.
  Before recommending a take of an organism, count the parts that have a
  real number (stamens, petals, legs, fins, fingers) and say "exactly six
  stamens" in the prompt. (2026-10-27, painted-diagrams lily page,
  pz4_budowa_rosliny_qwen_v3)
- **An interior-only cut-away invents the building.** A Hagia Sophia interior
  view was rejected („none”): "the back part is weird. doesn't look like hagia
  sophia". Qwen made up the far wall (an apse of stacked window rows), and
  nothing of the known silhouette was left. Draw a landmark from outside, or
  as a cut-away that keeps its exterior (dome, buttresses) in frame; that
  take was accepted. (2026-10-27, painted-diagrams art page, v4) The redraw
  that passed named the real far end ("one half-dome over a small rounded
  apse with only three windows; never a flat wall") with `rows of windows
  stacked on the far wall` in `negative_prompt`. The owner picked the take
  that fills the frame edge to edge over the recommended one with a faded
  vignette. (2026-10-27, hagia-redraw-v2, painted_diagrams_v7)
- **A church apse gets a door; an edit cannot remove it.** Every interior
  take put a wooden door in the apse, where the altar stood (flagged after
  the owner's pick). A Qwen edit asked to remove only the door repainted
  the whole apse white (4/4). Name "no door" in the prompt from the start;
  for a small defect on a picked take, copy a clean neighbouring patch
  (`painted_patches.yaml`, `patch_painted_takes.py`). (2026-10-27, v7/v8)
- **A labelling subject must fill the frame.** The first painted tomato was a
  third of the picture's width, so its flowers were ~15 px on a phone. "Fills
  the whole picture from edge to edge, drawn large", with every labelled part
  large and separate, fixed it (v2, picked). (2026-10-27, painted-diagrams
  exploration, pz4_budowa_rosliny_qwen_v2)
- **Pale subjects vanish on a cream ground.** Ivory skeletons on cream lacked
  contrast. "Plain soft light blue-grey background … clear darker outlines on
  every bone" fixed it (v2, picked). Tint the background for any white or
  ivory subject. (2026-10-27, painted-diagrams art page, painted_diagrams_v2)
  A white snowflake season card on the object prefix's "plain very light
  background" vanished and was answered „none”; the redraw sets it on "a soft
  blue round disc". (2026-11-06, przyroda1-w0-first-round) A cream hen's egg
  on a small earth patch was „too white on a white background”; a light-brown
  egg with a dark outline in a golden-straw bed reads (4/4). (2026-11-27,
  review #64, przyroda1_review64_jajko)
- **A section with lids floats the lids.** Asked for an eye cross-section
  with eyelids, Qwen drew closed-eye shapes floating in front of the cut
  eyeball (4/4, v2). Compose two views instead (front + section,
  `compose_painted_diagrams.py`). (2026-10-27, painted-diagrams, v2)
- **"Przekrój" in the stem needs a cut slice.** Landform pictures drawn as
  perspective landscapes (v1) made the stem „przekrój” untrue; a cut-slice
  prompt showing the ground in section (v3) was picked. (2026-10-27,
  painted-diagrams art page, painted_diagrams_v3)
- **Edit-mode re-pose copies the reference pose.** "Keep the character in
  `<image1>` exactly as it is" turned "talking" and "listening" into the
  hello wave. Say "redraw in a completely NEW pose, keep only its design",
  name what NOT to copy (the wave, walking legs, light rays), and spell out
  arms, legs and mouth per pose. (2026-10-11, mascot_poses_v1)
- **Busy scenes grow crowds with bad faces.** "Lots of small delightful
  details" plus a face sentence in the shared prefix filled scenes with small
  children whose faces were off; 22 of 48 reveal pictures went back. Detail
  belongs to objects and landscape; at most one or two people, drawn large,
  and the face sentence only on prompts that have a person.
  (2026-10-11, reveal-pictures page)
- **Unasked animals come out weird.** Scenes gained hedgehogs, foxes, rabbits
  and strange half-animals the prompt never named. Name the animals you want
  (one or two, real species); list the rest in `negative_prompt` at
  `cfg: 4`, since cfg 1 ignores it. (2026-10-11, reveal-pictures page)
- **Teeming creatures read as creepy.** An ant-colony cut-away and a
  Nutcracker army were ruled "creepy". Avoid swarms, insect close-ups and
  rows of identical figures; choose a calmer subject for the same idea.
  (2026-10-11, reveal-pictures page)
- **For scenes the owner prefers cfg 4.** The cfg 4 + `negative_prompt`
  redraws (brighter, flatter, fewer stray figures) were ruled "nicer" than
  the accepted cfg 1 paintings, and the whole reveal set was redrawn to
  match. Draw full scenes at cfg 4 with a negative prompt from the start;
  cfg 1 stays for mascot edits. (2026-10-11, reveal-pictures-redo)
- **Fairy tales get modern props.** "A road towards a castle" drew asphalt
  with lane markings in every take of Puss in Boots. For a period scene,
  name the period surface ("old dirt track with wheel ruts", "horse-drawn")
  and put `asphalt, road markings, car` in `negative_prompt`.
  (2026-10-11, reveal-pictures-restyle)
- **Sparse object subjects summon onlookers.** At cfg 4 a pipe junction and
  an empty interview table each grew people in 6 of 6 takes, even with
  people words in `negative_prompt`. Hands-only compositions, or a close
  view where the object fills the card edge to edge, stopped it (2 of 106
  redraw takes had a stray person). (2026-10-18, polski7-card-batch)
- **Thin long subjects vanish at card size.** A taut string across a wide
  horizontal composition became a hairline that disappeared at 100 px after
  the trim. Put the subject on the diagonal and make the cord thick.
  (2026-10-19, polski7-card-redraws)
- **A redraw needs a new subject, not a new take.** Three takes of the same
  idea for a rejected card were answered „none”. Three different subjects
  were answered at once. (2026-10-19, polski7-card-czytam-v3)
- **A chrysalis grows eyes.** "A pale green butterfly chrysalis" came back
  with dark segment marks that read as a pair of eyes (4/4, ruled "creepy").
  Describe a faceless shape only ("smooth, shaped like a small green pear,
  evenly coloured, plain surface") and put `eyes, face, spots, dots` in
  `negative_prompt` at cfg 4: 4/4 featureless. Same risk for cocoons, seeds,
  pods. (2026-10-20, pol3-card-art-v1/-v2)

[... 60+ further lessons cut ...]
