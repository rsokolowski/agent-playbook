<!-- Full file: source `docs/superpowers/specs/2026-10-29-review-panel-uplift-design.md` in the private Umiesz repo, as of 2026-11-17. Hostnames, internal paths and logins redacted. -->

# Admin review panel uplift: current shells, keyboard review, preset errors

**Date:** 2026-10-29
**Status:** approved by the owner in chat on 2026-10-29 ("just start"). The calls marked *(builder's call)* were made without the owner. Amended 2026-11-17: the frames no longer reload per case — the screen moves them with a `goto` message and a frame asks with `ready` (`reviewBridge.ts`); frame audio pill: `2026-11-17-review-frame-no-audio-badge`. Amended 2026-11-17 (screen layout, owner's chat request): see `docs/EXERCISE_FRONTEND_IMPLEMENTATION.md` → „Owner review screen”.
**Extends:** `2026-08-13-exercise-review-workflow-design.md` (the `/admin/review` workflow). Everything not named here is unchanged.

## Why

The owner is about to review every course case by case at `/admin/review`. They asked for four things:

1. The frames must show the screen a child actually gets in each shell.
2. Audio is low priority.
3. Most of the review should be doable from the keyboard.
4. Errors should be predefined, chosen from what past fixes show recurs.

Today the frames render `mode="review"` with the old builder/preview chrome: `SessionHeader`, the title card, the side panels and the two-control audio row. Since `2026-10-06-clean-exercise-chrome`, a live session has none of that. It has one `CleanTopBar`, the packed `CleanReadToggle`, and no panels. So what the owner reviews is not what a child sees. On top of that, only `D` and `F` are bound, keyboard focus is lost the moment a frame is clicked, and every complaint is free text.

## Goals and non-goals

- **Goal:** the owner can go through a course with almost no mouse use. For each case they look, optionally solve or "send correct", then either press `D` or press `F` and a digit. Each complaint carries a category that tells the fix session which playbook to use.
- **Non-goal:** new audio-review tooling. Owner ruling 2026-10-29: audio approval through DONE is obsolete. All audio is approved by default, and the owner rules on Whisper mismatches only (there are none today). `D` asserts content and look only.
- **Non-goal:** cross-frame input mirroring (still out of scope), and any change to the agent loop beyond carrying the category.
- **Anti-goal:** a review shortcut that fires while the owner types inside a widget, or that steals a key a widget uses. The arrow keys are a widget's: `NumberLineExercise` and `OsCzasuExercise` listen for them on `window`.

## 1. Frames follow the current shells

- `ExerciseContainer`: `cleanChrome` becomes `(mode === 'live' || mode === 'review') && !plainChrome`. A review frame therefore draws the same `CleanTopBar`, packed read control and panel-less column that the live session draws in that band. Builder and preview keep today's chrome. Every `cleanChrome` branch must be audited for live-only assumptions:
  - The ✕ (`onClose`) is drawn but inert in review. Navigating would replace the iframe with the child hub.
  - The chips render only from the session state that review has.
  - The `Zgłoś uwagę` flag is drawn in review. Pressing it emits a `report` event (§3), which opens the screen's case palette.
- The reviewer controls move out of the frame and onto the screen: the case navigator, „Wyślij poprawną", „Resetuj przypadek" and the graded-result line. `SessionHeader`'s review-only code remains for builder/preview but is no longer reached in review.
- The new container props are review-only and ignored in every other mode:
  - `reviewCommand?: { kind: 'send-correct' | 'reset'; nonce: number }`. Each new nonce runs the existing `handleReviewSendCorrect` / `handleReviewResetCase` once.
  - `onReviewEvent?: (event: ReviewFrameEvent) => void`. The events are:
    - `{ type: 'case', caseKey }` whenever the case on screen changes, for example after „Następne pytanie".
    - `{ type: 'graded', caseKey, correct, score }` after every real review grade.
    - `{ type: 'report' }` from the flag.
- `ReviewFramePage`:
  - The root wrapper matches `ChildLayout`'s (`min-h-screen flex flex-col relative` plus `data-shell-band`), keeping the existing `data-shell-*` attributes.
  - It bridges the props to `window.parent` through `postMessage`, and checks that each message is same-origin and carries the right source marker:
    - The parent sends to the frame with `source: 'umiesz-review'`.
    - The frame sends to the parent with `source: 'umiesz-review-frame'` and `frame: 'desktop' | 'mobile'`, taken from a new `?frame=` parameter.
  - It forwards review hotkeys to the parent as `{ type: 'key', key, shiftKey }`. A key is forwarded only when all of these hold:
    - The key is in the hotkey set of §2. Letters and `?` only, never arrows, digits, Enter, Space or Escape.
    - No Ctrl, Meta or Alt modifier is held.
    - The target is not a text-entry target (same rule as today's `isTypingTarget`).
    - The event was not `defaultPrevented`.
  - Without this forwarding, every shortcut dies the moment the owner clicks into a frame to solve the case.
- **Sound** *(builder's call, from the owner's "audio not a big deal")*:
  - Both frames load with `muted=1` by default, so no auto-narration plays.
  - `A` toggles sound for the desktop frame only. The phone frame stays muted, as today.
  - 🔊 taps always speak.
  - The choice persists in `localStorage` (`review.soundOn`).
- **Case sync:** a `case` event from either frame moves the screen's `caseIndex` to that case. Both frames then reload to the same `?case=`, so the two frames never disagree.

## 2. Keyboard map

The screen listens on its own `window` and also accepts `key` messages forwarded from the frames, and sends both through one dispatcher. The table below is the whole map. The `?` key opens a help overlay with the same table, and every button shows its key in its label or tooltip.

| Key | Action |
|---|---|
| `D` | Zrobione → next case still to check (today's behaviour) |
| `U` | Cofnij „zrobione" on the current case |
| `F` | Open the preset palette for the CASE |
| `Shift+F` | Open the preset palette for the EXERCISE |
| `J` / `K` | Next / previous case. `→` / `←` work too, but only when focus is on the screen itself, never forwarded from a frame |
| `G` | Jump to the next case that still needs checking (`nextUnreviewedIndex`) |
| `C` | „Wyślij poprawną", sent to both frames |
| `R` | „Resetuj przypadek", sent to both frames |
| `V` | „Zweryfikowane" on the current case's first ADDRESSED thread |
| `O` | „Otwórz ponownie" on the same thread (opens the comment box) |
| `N` | Next exercise of the same course and grade that is not yet `done` (rollup from `reviewAPI.getExercises`); needs `course_id` + `grade_level` in the URL, otherwise a notice |
| `A` | Sound on/off (§1) |
| `P` | Show/hide the phone frame |
| `S` | Cycle the forced shell: z klasy → A1 → A → B → C → z klasy |
| `?` | Shortcut help |
| `Esc` | Close the palette, the comment box or the help |

**Palette keys.** The palette, the comment box and the help are exclusive: while one is open, no other hotkey fires.

- `1`…`9` and `0` pick a preset and move focus to the optional comment box.
- `Tab` goes straight to the comment box without a preset, which files the complaint as category `other` with the comment required.
- `Enter` submits. `Shift+Enter` makes a new line in the comment.
- `Esc` cancels.

## 3. Preset errors

The presets come from the classes that past fixes show recur. An Opus sweep of `type:feedback` / `type:qa` issues, about 1 500 merged PR titles, the art-framing, band-demand and hint audits, and `PATTERNS.md`. Its evidence is quoted per row.

The labels are owner-facing admin copy. The category ids reuse the in-app taxonomy (`feedbackPresets.ts`) where the meaning is the same (`layout`, `wrong_grade`, `broken`). The first three rows are the owner's own.

| Key | id | Label | Fix playbook (for `process-review-feedback`) | Evidence |
|---|---|---|---|---|
| 1 | `nonsensical_task` | Treść zadania bez sensu | Rewrite the stem's logic in the content JSON or generator. Re-key `speakable` | #2346, #173, #171; band audit "deictic stem over no picture" |
| 2 | `layout` | Niepoprawny wygląd | Widget or CSS under `components/exercises/`, following the band rules. Render at 360 / 412 / 1280 px | 63 phone/fit PRs; #2713, #2255, #3582 |
| 3 | `ugly_picture` | Obrazki są nieładne | Regenerate with Qwen (`generate-assets`, `provider: qwen`). Bound by `2026-09-23-faces-and-skin`: redraw, never caption. Pick the best take; the owner re-reviews it in the frame | ~121 art PRs; #236–#238, #2583 |
| 4 | `picture_mismatch` | Obrazek nie pasuje do treści | Fix the stem or the art spec so the text and the picture agree, then regenerate. This is not a style regen; `PHASE4B_ART_FRAMING_PASS.md` applies | art-framing audit (182 REVIEW rows); #681, #357, #2121 |
| 5 | `wrong_answer_key` | Błędny klucz odpowiedzi | `grading_data` or the options: the key is wrong, or a second answer also fits | #4020, #2120, #4257 |
| 6 | `bad_hint` | Zła podpowiedź lub wyjaśnienie | Hint / hint2 / distractor / common-error text, per `HINT_AUTHORING.md` (reason code in `agent_notes`, check 15). Offline only | 68 hint PRs; #4371, #4339, #2913 |
| 7 | `answer_leak` | Zdradza odpowiedź | Find the channel: hint, art, `speakable.options`, or the serve payload | #4328, #1395, #3646 |
| 8 | `text_error` | Błąd merytoryczny lub językowy | Check the fact against the course knowledge sheet or textbook, or fix the language or notation (#4109 / #4231 rulings) | #357, #3867, #4211, #4289 |
| 9 | `wrong_grade` | Nie dla tej klasy | Not taught yet, or the wrong band register: knowledge sheet, `beyond_podstawa` / difficulty, or move the case. Changing what a course teaches is escalated | band-demand audit (52 rows); #4021, #2647 |
| 0 | `broken` | Nie działa | Widget interaction, or the grader rejects a correct answer (`EXERCISE_TYPES_REFERENCE.md`) | #2297, #1209, #414 |
| Tab | `other` | Inna uwaga (tylko opis) | Read the comment | — |

The other classes the sweep found:

- **Dropped:** "duplicate case", which cannot be seen one case at a time.
- **Folded in:**
  - "voice" goes to `other`, because audio is not the owner's focus.
  - "explanations" goes into row 6.
  - "factual" and "language" are merged into row 8, since both are edits to the case text.

Every preset is offered at both scopes. At EXERCISE scope, `ugly_picture` means the card art or every picture.

**Data.**

- `review_feedback.category` is a new column: `String(40)`, nullable, so rows filed before this have none. It is set on create and kept unchanged across reopen.
- `ReviewFeedbackCreate.category` is an optional `Literal` of the ids above plus `other`. `ReviewFeedbackOut.category` returns it.
- The message rule is unchanged: required and non-empty. The screen sends the comment, or the preset's label when the comment is empty.
- `automation/review-agent/review_db.sh get` and the dispatcher's payload carry `category`.
- `process-review-feedback` §2 routes on it, with one playbook line per id.

**UI.** The palette is an overlay over the frames, not an in-flow box, so the frames never jump when it opens. Each thread shows its category label as a chip. The frontend owns the labels and keys (`pages/admin/review/reviewPresets.ts`). The backend owns only the id list, and an unknown id is a 422.

## 4. Screen layout

The layout below is *(builder's call)*.

- A sticky top toolbar holds:
  - a compact title line with the back link;
  - the case strip with its status dots;
  - the verdict buttons, each with its key;
  - the graded-result chip of the last `graded` event;
  - the grade and shell selects, the sound and phone toggles, and `?`.
- Under the toolbar the two frames sit side by side, as today.
- Below the frames: the AI layers, then the threads.
- The notice line stays in the toolbar.

## 5. Testing, QA, docs

- **pytest:**
  - `category` round-trips on create and is kept on reopen.
  - An unknown category gets a 422.
  - A row without a category still serialises.
- **jest:**
  - The hotkey dispatcher: typing targets suppress it, a modifier suppresses it, an open palette suppresses it.
  - Digit → preset → submit posts the category.
  - A forwarded `key` message is honoured only from the same origin with the right source.
  - A review frame renders `CleanTopBar` and no `SessionHeader`.
  - `reviewCommand` runs send-correct once per nonce.
- **Walk:** on a seeded instance, review one klasa-1 and one klasa-5 exercise by keyboard only (screenshots of both shells, the palette, the help).
- **QA item:** `admin-przeglad-skroty-i-kategorie` (admin panel).
- **Docs:**
  - Add a pointer in the 2026-08-13 spec's deltas.
  - Correct the `models/review.py` docstring, which still says DONE approves audio.
  - Add a `docs/README.md` index line.
  - Record a decision page for the audio ruling.
