<!-- Full file: source `.claude/skills/present-decision/SKILL.md` in the private Umiesz repo, as of 2026-12-03. Hostnames, internal paths and logins redacted. -->

---
name: present-decision
description: Use when the owner has to look or listen before the work can go on — pick one of several generated images, rule on a synthesised clip, approve a UI mock from Playwright screenshots — or put a product/UX/content decision in front of the owner with background, a real example and side-by-side options. Builds a static decision page, prints one link to hand over, and parses the block the owner pastes back.
---

# Present a decision to the owner

Design: `docs/superpowers/specs/2026-09-07-claude-review-decision-pages-design.md`.
Builder: `scripts/decision_page/build.py` (stdlib only, no venv needed).

You write a small JSON manifest. The builder renders one static page, copies the
assets next to it and prints **one line — the link**. You hand that line to the
owner. Work that does not depend on the answer goes on, and the link is
repeated in the last message of the turn, which is the one the owner reads. The owner clicks through the page and pastes a block back into the chat (JSON
lines, or the `decision:` answer block of a `ruling` page); `parse` turns it
into JSON.

## Not everywhere

**Never in the cloud sandbox** (`CLAUDE_CODE_REMOTE=true`) — the owner cannot
reach a page published there, and `build` refuses with exit 2. On the home GPU server dev
boxes the link is `https://<owner-review-host>/...` (Cloudflare Access: the
owner's email only; `--shared` below for the contributor); on the WSL laptop/desktop it is a `\\wsl.localhost\...`
file link. A page with audio is the exception there: the owner's browser did
not play clips from that file link (historia 5, 2026-10-06), so serve the
page directory with `python3 -m http.server <port>` and hand over
`http://localhost:<port>/index.html`.

## Who may read the page — private vs shared

Two hosts, two audiences (design
`docs/superpowers/specs/2026-11-06-collaborator-onboarding-design.md` §4.6):

- **`<owner-review-host>` is the owner's.** The default `build` on a dev
  box lands there (Access: the owner only). Any page holding a child's or a
  user's personal data — prod feedback screenshots, session-review material
  (a visitor's click path, replays, account data), photos of any family,
  the owner's included — is built this way and never goes to the shared
  host, whoever asked for it.
- **`<shared-review-host>` is the shared section** (Access: the
  owner + the contributor), on its OWN hostname on purpose: a page runs
  JavaScript, so a page the contributor uploads must never execute on the
  origin that serves the owner's private pages. Put a page there for the
  contributor to see, or when the contributor is the one asking the owner to
  rule. **The issue agent builds here by default**
  (`2026-11-09-issue-agent-pages-shared`); the personal-data rule above still
  wins.
- **A contributor session publishes only to the shared host** —
  `build.py build --publish` (below). It has no access to
  `<owner-review-host>` and must not try to reach it.

## Do it

    python3 scripts/decision_page/build.py build <manifest.json>
    # → \\wsl.localhost\Ubuntu\...\2026-09-07-pol1-zwierzeta\index.html   (hand THIS to the owner)

    # share with the contributor too (dev boxes: the page lands in
    # <shared-pages-dir>/ — a sibling of <owner-pages-dir>, never
    # inside it — and the link is claude-review-shared...):
    python3 scripts/decision_page/build.py build <manifest.json> --shared
    # → https://<shared-review-host>/2026-11-06-<slug>/

    # from a machine that does not hold the shared mount (a contributor's
    # laptop): build locally AND upload to the shared host; needs
    # CLAUDE_REVIEW_CLIENT_ID + CLAUDE_REVIEW_CLIENT_SECRET in the environment
    # (the Cloudflare Access service token allowed to upload; URL override:
    # CLAUDE_REVIEW_UPLOAD_URL, https only):
    python3 scripts/decision_page/build.py build <manifest.json> --publish
    # → https://<shared-review-host>/2026-11-06-<slug>/
    # a failed upload prints the server's reason; retry it without a rebuild:
    python3 scripts/decision_page/build.py publish <page dir>

    python3 scripts/decision_page/build.py parse < paste.txt   # → {"papuga": {"verdict": "a", "note": ""}}
    python3 scripts/decision_page/build.py parse --page <page dir or manifest.json> < paste.txt   # validates; exit 3 on a bad id/verdict
    python3 scripts/decision_page/build.py link <page dir>     # reprint an old link — a page in
                                                               # <shared-pages-dir>/ or one that
                                                               # was published prints its shared link

Manifest (`scripts/decision_page/examples/{audio,art,ui,choice,ruling}.json`
are working copies — copy one and edit; asset paths are relative to the
manifest):

```json
{
  "kind": "art",
  "slug": "pol1-zwierzeta",
  "title": "Parrot for the animals pool (polski, klasa 1)",
  "context": "one or two sentences: what is being decided and why",
  "viewports": [[360, 640], [768, 1024], [1280, 800]],
  "items": [{
    "id": "papuga",
    "prompt": "Which parrot?",
    "assets": ["out/papuga-a.png", "out/papuga-b.png"],
    "options": ["a", "b", "none"],
    "recommendation": "a",
    "reason": "flat colour, no anthropomorphic face"
  }]
}
```

| kind | assets | extra item fields | default options |
|---|---|---|---|
| `audio` | clips, played inline | `text`, `transcript`, `distance` | `ok`, `retake`, `skip` |
| `art` | images side by side, click to enlarge | `context_assets`: `[{"asset", "label"}]`, pictures shown under their label after the buttons and never an option (the card a take must differ from) | one letter per asset + `none` |
| `ui` | one screenshot per viewport, in `viewports` order, under tabs | `variants`; page-level `study` required | `approve`, `change` |
| `choice` | none — a `choice` item with assets is rejected | `detail`, `group` | none: a ruling **must** name its options |
| `ruling` | `example.assets` (the real now) and per-option `assets` (the after) | `question`, `problem`, `example`, `technical`; options carry `label`, `outcome`, `cost`, `risk`, `reversible`; page carries `question`, `background`, `issue`, `pr` | none: ≥2 options, all fields required, plain-language fields linted |

Every kind may carry a top-level `study`; a `ui` page must:
`{"id": "<study directory>", "changed": ["b2 — …"]}` from a user study, or
`{"none": "<reason>"}` (`user-study` skill, "What goes on the page").

A `ui` item deciding between CANDIDATE layouts carries `variants` instead of
`assets` — one candidate per entry, each with its own screenshot per viewport.
The page then shows two rows of tabs (which mock × which width) over one frame,
and the options default to the candidate keys plus `none` („change nothing"),
so the ruling names the layout rather than approve/change. A variant may also
carry `outcome`, `cost` and `risk` (shown under its note; `outcome` is linted
like a ruling's) — that is the shape for a stylistic decision, where every
option must be a real screenshot. Any item may also
carry a `table` — the measurements behind the ruling, on the page where the
owner rules, instead of in a message they have to scroll back to. Every
count, cost or „stays as it is” line is measured before the page goes out,
never estimated (playbook trap 213):

```json
{
  "id": "tacka", "prompt": "Which tray layout?",
  "variants": [
    {"key": "a", "label": "speakers in a column on the right",
     "assets": ["out/a-360.png", "out/a-768.png", "out/a-1280.png"],
     "note": "tray 376 px · 4 of 6 cards below the fold"},
    {"key": "c", "label": "two columns", "assets": ["out/c-360.png", "out/c-768.png", "out/c-1280.png"]}
  ],
  "table": {"columns": ["variant", "tray", "below the fold"],
            "rows": [["a", "376 px", "4 of 6"], ["c", "238 px", "2 of 6"]]},
  "recommendation": "c", "reason": "lowest tray, every item keeps its speaker"
}
```

`choice` is the text-only kind: rulings with lettered options, for a decision
with nothing to look at (which way to fix a pool, whether a leak is acceptable,
how to price a trade-off). Its options carry a `label` — the sentence the owner
is choosing between, which does not fit on a button — and its items may carry a
`group`, rendered as a heading in manifest order:

```json
{
  "id": "O6", "group": "1. Must a named thing be drawn?",
  "prompt": "Draw the named noun, or neutralise the stems?",
  "detail": "Scope: 28 + 9 + 22 cases. Numbers and structure are already correct.",
  "options": [
    {"key": "draw", "label": "The nouns drawn as such. Needs new glyphs."},
    {"key": "neutralise", "label": "Stems rewritten to „4 grupy po 3” — a content pass."}
  ],
  "recommendation": "neutralise", "reason": "the cheap half, and the promise disappears"
}
```

`ruling` is the kind for a decision escalated to the owner — a product, UX,
content or cost choice the owner rules on **from the page, without the
thread**. Its format enforces what thin escalations left out: background,
the real "now", and side-by-side options whose consequences are visible.
Full contract: spec `docs/superpowers/specs/2026-09-28-owner-decision-rulings-design.md`
§3–§5; working copy `scripts/decision_page/examples/ruling.json` (#2145 E).

```json
{
  "kind": "ruling", "slug": "kartkowka-carrier",
  "title": "Składnia kartkówka: the same sentence in several tasks of one session",
  "question": "How should we stop one sentence from coming back as a new task in the same kartkówka?",
  "background": "1–5 plain sentences an outsider needs; linted",
  "issue": 2145,
  "items": [{
    "id": "E", "question": "Which way do we make a kartkówka show a carrier sentence at most once?",
    "problem": "plain language, what goes wrong for the child; linted",
    "example": {"text": "the real session, verbatim: task 1 „Nazwij każdą część zdania.” (tiles „Kibice” „czekają” „na mecz”), task 3 …, task 5 …",
                "assets": ["assets/kartkowka-carrier-now.png"]},
    "options": [
      {"key": "E1", "label": "Mark related tasks in the content",
       "outcome": "what the child/parent sees after, worked against the example; linted",
       "cost": "agent cycles, regeneration, audio, owner time — implementation terms allowed",
       "risk": "one concrete miss it can produce", "reversible": true},
      {"key": "E2", "label": "Let the drill recognise the sentence by its wording",
       "outcome": "…", "cost": "…", "risk": "…", "reversible": true,
       "assets": ["assets/after-e2.png"]}
    ],
    "recommendation": "E1", "reason": "one or two sentences",
    "technical": "implementation vocabulary, collapsed under „Technical detail”; never linted"
  }]
}
```

Page: `kind`, `slug`, `title`, `question`, `background`, `items` required;
`repo` (default `umiesz/edu-platform-v2`), `issue`, `pr` (ints, rendered
as GitHub links) and `context` optional; `viewports` rejected. Item: `id`,
`question`, `problem`, `example` (`text` non-empty or ≥1 existing asset),
`options` (≥2), `recommendation` (one of the keys), `reason` required;
`technical` and `group` optional; `assets`, `variants`, `table`, `detail`,
`prompt` and bare-string options rejected — the error names the field to use
instead. Option: `key`, `label` (aim for ≤ 8 words; not enforced), `outcome`, `cost`, `risk`
required; `reversible` (bool, a badge) and `assets` optional. `id` and `key`
match `^[A-Za-z0-9][A-Za-z0-9_.-]*$` — they are the two sides of an answer
line. `background` is at most 5 sentences. The **anti-jargon lint** fails the
build on `background`, `problem` and any `outcome` that carries a backtick,
snake_case, a file name, a function call, a `path:line`, a path or a URL —
`<field> reads like code (<rule>): "…" — move it to cost, risk or technical`.
The page's textarea holds an answer block instead of JSON lines:

```
decision:2026-09-28-kartkowka-carrier
E: E1
F: F1 — note text
```

Read it with `parse --page <built page dir | manifest.json>`: an id not on
the page, a verdict that is not one of that item's keys, or a `decision:`
header naming another page is reported on stderr, the record is dropped and
the exit code is **3** (0 ok, 1 usage/IO, 2 cloud refusal); a valid but
partial answer exits 0 with `undecided: <ids>` on stderr. `E: ? — note` is a
note without a pick (the owner declined the options and said why): it is
passed through with an empty verdict and still listed as undecided — read the
note before asking again. With `--page` on a ruling page,
`parse` also accepts a plain reply — bare option keys unique across the page
(`E1, F1`), and `C1 with the neutral title.` puts the rest of the line into
`note`. Keys are taken only from a line of keys (`E1, F1`), a line that
opens with a key, or a typed `E: E1` line; a key inside prose („Go with E2,
but not F1") or two keys of one item (`E1 or E2`) is never a pick — that item
is dropped (`ambiguous: E` on stderr): read the comment and ask again. Without `--page` nothing is validated and item lines without the
header are ignored.

An item of ANY kind may carry `group` — a heading rendered above it, in
manifest order. Use it when one page holds more than a screenful of items that
divide naturally (139 sourced photographs across seven pools).

Options may be bare strings on every kind except `ruling` (`["yes", "no"]`); the label is then empty.
A `recommendation` that is not one of the item's own options is rejected — a
typo there would silently make "Uzupełnij zaleceniami" skip the row.

Titles, prompts, labels, notes and reasons are English — only the owner reads
them, like everything else (this skill, your chat). What stays Polish is the
product itself: when an option IS copy a child or parent would read (a button
label, a line of narration, a case prompt), quote it verbatim as shipped.
Pages built before 2026-09-13 are Polish; that is legacy, not the rule.

## Rules

- **Few tokens.** You write the manifest, never markup. Do **not** read the
  rendered page back, do not paste HTML into the chat, do not screenshot the
  page you just built.
- **Keep it small, but complete.** Items the owner must rule on, a
  recommendation and a one-line reason. On a `ruling` the page *is* the
  context: background, the real now and each option's outcome live on the
  page, because the owner rules from the page, not from the thread.
  Everything else (measurements, replays, diffs) stays in the PR, the ledger
  or the issue, or under `technical`.
- **Always recommend.** Every item gets `recommendation` + `reason`; the page's
  "Uzupełnij zaleceniami" button is how the owner clears a long page in one
  click, and an item without one cannot be cleared that way.
- **UI mocks are real screenshots** — one Playwright shot per viewport, taken
  in a running instance as the role the change is for (CLAUDE.md "Walk the UI"),
  never a synthetic frame.
- **Pages are immutable.** `build` refuses a slug that is taken; a revised page
  is a new slug (`…-v2`), so a link the owner already opened never changes
  under them.
- **Nothing is posted.** The page writes to `localStorage` and to its textarea,
  and to nowhere else. The paste-back is the only channel.

### Listening pages (`kind: "audio"`)

Measured on klasa-6 polski (2026-10-07/08): about twenty short strings took
five listening rounds, and one tile („for") went through three of them.

- **Check every recommendation against the owner's earlier answers before
  publishing.** Asset picks are not recorded in `docs/decisions/`, so the
  registry search does not find them; read the `answers.json` of the course's
  earlier listening pages and the course ledger instead, plus the standing
  audio rulings (`docs/AUDIO_TTS_DESIGN.md` letter names, the Phase-3 doc's
  deliberate conventions). Write the earlier answer into the `reason` („you
  skipped every ellipsis take on the 2026-10-07 page"), as the klasa-6
  `retake_listen` page did; a recommendation that reopens a settled form
  spends a round on it.
- **One page decides all open items.** Put every open string of the round on
  ONE page and give each 4–5 candidate forms (bare, quoted, pause, an
  example-word or apposition form, a reworded fallback) instead of 1–3, so a
  single round settles it. Each form is synthesised exactly as the pipeline
  sends it (`generate-audio` skill, „When to buy"), and a form that changes
  sibling options (a case-wide wrapper) shows the siblings too.
- The owner's ✓ takes are then imported, not re-rolled (`generate-audio`
  skill, „Short fragments").

## Asking the owner for a decision

Binding form: spec `2026-09-28-owner-decision-rulings-design.md` §7. Applies
to the issue agent and to interactive sessions alike.

- **Decide trivial things yourself.** Escalate only a real product / UX /
  content / cost choice. The manifest's own gate is the test: if you cannot
  write two options with *different visible outcomes* for the child or parent,
  you do not have a decision — pick one and move on.
- **Every decision escalation is a ruling page.** The only text-only
  escalation is "I lack access or permission to do X", phrased as what the
  owner must do (run a script on the host, grant a token, open a port).
- **Evidence first.** Capture the real "now" before writing the manifest: a
  Playwright screenshot from a running instance as the role concerned, the
  real case text, real data. Show each option's "after" as cheaply as is
  faithful — an existing screenshot, a worked example in `outcome`, a small
  diagram in the option's `assets`; do not prototype options. **Exception
  (owner):** a stylistic or visual decision gets a real screenshot of every
  option — a `ui` page with `variants` carrying `outcome` / `cost` / `risk`.
- **Study first** (`2026-11-30-user-study-before-decision-pages`). Before a
  page about anything a parent, a child or a teacher sees in the app goes out,
  run a user study on the draft, improve the options with what it finds and
  mark its verified evidence on the page: skill `user-study`
  (`.claude/skills/user-study/SKILL.md`) says when one is due, how to run it
  and which study lines the page may carry.
- **Self-check before publishing** — the four things the owner said past
  escalations lacked. Reread the page as someone who has not seen the thread:
  (1) `background` gives the context an outsider lacks — what the feature is,
  who it serves, what happened so far, in the owner's words not the thread's;
  (2) `example` shows the problem as it really occurred — real screen or case
  text, not a description; (3) each option's `outcome` says what the child or
  parent will see afterwards, worked against that example, so the consequences
  sit side by side; (4) there is a visual — the now as a screenshot, an image
  on any option whose result can be seen. Missing one → fix the manifest.
- **The comment shrinks to three lines**; everything else is on the page:

  ```
  State: <what is done, 1 line>. <what is blocked, 1 line>.
  Decision needed: https://<owner-review-host>/2026-09-28-kartkowka-carrier/
  Paste the page's answer block here as a comment.
  ```

- **Reading the answer.** `parse --page <dir>` on the reply's body; a plain
  reply („E1, F1", „C1 with the neutral title.") counts via the bare-key path.
  Exit 3 or `undecided:` → ask only about what is missing, in one short
  comment that repeats the link. Otherwise it is a directive per item. A page
  that carried a study: close it (`study.py close`, `user-study` skill,
  "Closing a study").
- **Record the ruling** in the same PR or session that acts on it:
  `scripts/decisions.py record --page <dir> --verdicts <parse output> --ruled-by <login of whoever answered> --scope a,b`
  (a `choice` page records a pick and needs `--subject <the screen, course or
  asset it governs>`; a `ruling` page records policy). Then reword each drafted `ruling:` as a standing rule
  (`docs/decisions/README.md`). A ruling that is not in `docs/decisions/`
  will be asked again. Asset picks (`art`, `audio`, `ui`) are not recorded.
- **The implementing brief quotes the ruled option's outcome from the page,
  word for word**, for every viewport and role the option names, and the
  lane's review checks the build against the page, not against the brief.
  The D74 sort-board page said that layout B also moves the tray on tablet
  and desktop. The brief said „phones only”, and the build kept the old
  order at ≥ 768 px until a walk caught it (klasa-6 polski, `e26f4991f`).
- **Before writing a page, search the registry**:
  `scripts/decisions.py search <terms>`. If the owner has already ruled, apply
  the ruling. Only a real conflict between a standing ruling and a new
  situation is a new question, and the page says which ruling it would
  supersede.
- **Pages are immutable.** A revised question is a new slug and a new comment;
  never edit a published page.

## Escape hatch, and paying it back

When the template cannot express the decision, hand-author the HTML — keep the
decision block format (`{"id","verdict","note"}` JSON lines in a textarea) and
publish it through the same plumbing so hosting and links do not change:

    python3 scripts/decision_page/build.py build --page mine.html --slug <slug> \
        --title "…" --kind art --assets ./shots

In the **same change**, either extend `scripts/decision_page/template.html` (and
its tests) so the next agent does not need the hatch, or add a row to
`docs/TODO_DEFERRED_LEDGER.md` naming what the template lacked.

## Tests

    cd backend && venv/bin/python -m pytest tests/scripts/test_decision_page_build.py tests/scripts/test_decision_page_study.py -q --no-cov
