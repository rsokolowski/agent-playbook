<!-- EXCERPT: source `.claude/skills/present-decision/SKILL.md` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). 375 lines. Kept: lines 1-98 (where pages are hosted and who may read them, build and parse, the manifest), 194-215 (ruling pages and the anti-jargon lint), 292-314 (when to ask the owner at all). Cut: the kinds table, variants, listening pages, rules, escape hatch, tests. Hostnames, internal paths and logins redacted. -->

---
name: present-decision
description: Use when the owner has to look or listen before the work can go on — pick one of several generated images, rule on a synthesised clip, approve a UI mock from Playwright screenshots — or put a product/UX/content decision in front of the owner with background, a real example and side-by-side options. Builds a static decision page, prints one link to hand over, and parses the block the owner pastes back.
---

# Present a decision to the owner

Design: `docs/superpowers/specs/2026-09-07-decision-pages-design.md`.
Builder: `scripts/decision_page/build.py` (stdlib only, no venv needed).

You write a small JSON manifest. The builder renders one static page, copies the
assets next to it and prints **one line — the link**. You hand that line to the
owner. Work that does not depend on the answer goes on, and the link is
repeated in the last message of the turn, which is the one the owner reads. The owner clicks through the page and pastes a block back into the chat (JSON
lines, or the `decision:` answer block of a `ruling` page); `parse` turns it
into JSON.

## Not everywhere

**Never in the cloud sandbox** (`CLAUDE_CODE_REMOTE=true`) — the owner cannot
reach a page published there, and `build` refuses with exit 2. On the home server dev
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
    # inside it — and the link is on <shared-review-host>):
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

[... cut: the table of page kinds, ui variants and measurement tables, the ruling-page manifest example ...]

Page: `kind`, `slug`, `title`, `question`, `background`, `items` required;
`repo` (default `<private-repo>`), `issue`, `pr` (ints, rendered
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


[... cut: remaining field rules, general rules, listening pages ...]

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

[... cut: the publishing self-check, the comment template, the escape hatch, tests ...]
