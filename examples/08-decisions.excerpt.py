#!/usr/bin/env python3
# EXCERPT: source `scripts/decisions.py` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). 689 lines. Kept: the docstring and schema constants, the ranked search. Cut: parser, validate(), rendering, new/record (marked). Hostnames, internal paths and logins redacted.
"""The rulings registry: docs/decisions/<id>.md, one ruling per file.

Every product, process or tooling choice a ruler has made (the owner or
another login in RULERS, named in `ruled_by`) — on a decision page, in an
issue comment or in chat — lives here as one small file, so an
agent finds the standing ruling with one command instead of reading the doc
it was buried in, and a ruling is never re-asked or silently contradicted.

    scripts/decisions.py list [--scope TAG] [--kind K] [--all] [--dir D]
    scripts/decisions.py search TERM... [--kind K] [--limit N] [--dir D]
    scripts/decisions.py show ID [--dir D]
    scripts/decisions.py check [--dir D]               # schema; CI runs it
    scripts/decisions.py new --id ID --kind policy --ruled-by WHO --scope a,b --ruling-file F [--source S]
    scripts/decisions.py new --id ID --kind pick --subject TEXT --ruled-by WHO --scope a,b --ruling-file F
    scripts/decisions.py record --page DIR|manifest.json --verdicts parse.json --ruled-by WHO --scope a,b

`list` shows active rulings of kind `policy` by default — picks are one-shot
choices that would drown the standing rules; `--kind pick` shows picks,
`--kind any` both, `--all` every status. `search` shows both kinds, since the
choice an agent looks up is often a pick: it ranks id hits above
scope/subject hits above the ruling line above body hits, and policy above
pick within each rank.

File format (stdlib parser, so keep to it): a ``---`` frontmatter block of
``key: value`` lines, lists written ``[a, b]``, then a Markdown body.

    ---
    id: 2026-09-30-delegation-models          # == file name; date-first
    date: 2026-09-30                          # when the ruler ruled
    status: active                            # active | superseded | retired
    kind: policy                              # policy | pick
    #subject: worksheet create dialog         # required on a pick, absent on a policy
    scope: [delegation, review]               # lowercase tags; `list --scope`
    source: chat                              # chat | page:<dir> | issue:<n> | pr:<n> | doc:<path>
    ruled_by: rsokolowski                     # a RULERS login, or `agent`; see RULED_BY_FROM
    ruling: Opus and GLM are the only delegation models; never Fable.
    supersedes: [2026-09-01-old-id]           # optional
    superseded_by: 2026-10-05-new-id          # required iff status: superseded
    amends: [2026-09-15-other-id]             # narrows/extends it; status unchanged
    enforced_by: [.claude/hooks/bash_guard.py]  # optional; paths must exist
    ---
    Why, scope limits, evidence links. Short.

Stdlib only (like scripts/decision_page/build.py): it runs in the cloud
sandbox, on the agent boxes and in CI without a venv.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import importlib.util
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
DECISIONS_DIR = REPO_ROOT / "docs" / "decisions"

ID_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*$")
TAG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
SOURCE_RE = re.compile(r"^(chat|page:\S+|issue:\d+|pr:\d+|doc:\S+)$")
STATUSES = ("active", "superseded", "retired")
KINDS = ("policy", "pick")
REQUIRED = ("id", "date", "status", "kind", "scope", "source", "ruling")
KNOWN = set(REQUIRED) | {"subject", "ruled_by", "supersedes", "superseded_by", "amends", "enforced_by"}
#: Who may rule (ruling 2026-11-18-rulings-record-ruler): GitHub logins, the
#: owner first. A ruling's `ruled_by` names the person whose words it records;
#: adding a ruler is one entry here plus a ruling that says so.
OWNER = "rsokolowski"
RULERS: Tuple[str, ...] = (OWNER, "<contributor-login>")
#: `ruled_by: agent` — an agent made or inferred the call and no person stated it.
AGENT_RULER = "agent"
RULED_BY_VALUES = (*RULERS, AGENT_RULER)
#: A ruling dated from this day names its ruler; one dated before it and
#: silent on it was the owner's, who was the only ruler until then.
RULED_BY_FROM = _dt.date(2026, 11, 19)
#: Branches cut before `kind` existed still add rulings without it. Until this
#: date `check` warns and reads such a ruling as policy; from it, it fails.
KIND_GRACE_UNTIL = _dt.date(2026, 11, 23)
MISSING_KIND = "missing kind: add `kind: policy`, or `kind: pick` plus `subject: …` (docs/decisions/README.md)"
LIST_KEYS = {"scope", "supersedes", "amends", "enforced_by"}
#: A ruling is the one line `list` prints; anything longer belongs in the body.
RULING_MAX = 280
#: A pick names the one thing it was chosen for; a policy needs no subject.
SUBJECT_MAX = 80
#: Synonym scope tags, folded to the tag most rulings used (2026-11-09 audit).
#: `check` rejects an alias in a file; `list --scope` and `search` fold both
#: sides, so `--scope math` still finds `maths`. No closed list of scopes: add
#: an alias here when a new synonym turns up.
SCOPE_ALIASES: Dict[str, str] = {
    "math": "maths", "matematyka": "maths", "ui": "ux",
    "parent-ui": "parent-panel", "parent-ux": "parent-panel",
    "parent-dashboard": "parent-panel", "parents": "parent",
    "physics": "fizyka", "accessibility": "a11y", "infra": "infrastructure",
    "ai-models": "models", "model-delegation": "delegation",
    "families": "family", "children": "child",
    "klasa-1": "klasa1", "klasa-2": "klasa2", "drills": "kartkowki",
    "exercise": "exercises", "geometry-figures": "geometry", "audio-qa": "tts-qa",
    "dont-know": "nie-wiem", "voice": "voices",
    "parent-exercise-sets": "exercise-sets",
    "polski-grade1": "polski1", "polski-grade2": "polski2",
    "polski-klasa-3": "polski3", "polski-grade5": "polski5",
    "historia-klasa-4": "historia4", "historia-klasa-5": "historia5",
    "historia-grade5": "historia5", "historia-grade6": "historia6",
    "grade1-math": "maths1", "grade4-math": "maths4", "grade6-math": "maths6",
}


# [... lines 112-386 cut: scope aliases, the parser, validate() (the schema check CI runs: ids, kinds, supersede chains, enforced_by paths exist), rendering ...]

def _search_tier(d: Decision, terms: List[str]) -> Optional[int]:
    """The narrowest field set that contains every term: 3 id, 2 id/scope/subject,
    1 + ruling line, 0 + body; ``None`` when some term matches nothing."""
    id_h = d.id.lower()

    def at(tier: int, term: str) -> bool:
        if tier == 3:
            return term in id_h
        if term in id_h:
            return True
        if term in d.subject.lower():
            return True
        if any(term in tag.lower() or canonical_scope(term) == canonical_scope(tag)
               for tag in d.scope):
            return True
        if tier <= 1 and term in d.ruling.lower():
            return True
        return tier == 0 and term in d.body.lower()

    for tier in (3, 2, 1, 0):
        if all(at(tier, t) for t in terms):
            return tier
    return None


def cmd_list(args) -> int:
    wanted = _kind_wanted(args)
    hidden = 0
    for d in load_all(Path(args.dir)):
        if not args.all and d.status != "active":
            continue
        if args.scope and not any(canonical_scope(args.scope) == canonical_scope(t) for t in d.scope):
            continue
        if wanted != "any" and d.kind != wanted:
            hidden += 1
            continue
        print(_line(d))
    _kind_note(hidden, wanted)
    return 0


def cmd_search(args) -> int:
    terms = [t.lower() for t in args.terms]
    wanted = args.kind or "any"  # a looked-up choice is often a pick
    hidden = 0
    shown: List[Tuple[int, Decision]] = []
    for d in load_all(Path(args.dir)):
        if not args.all and d.status != "active":
            continue
        tier = _search_tier(d, terms)
        if tier is None:
            continue
        if wanted != "any" and d.kind != wanted:
            hidden += 1
            continue
        shown.append((tier, d))
    # Stable sorts composed: tier descending, policy before pick, then date
    # descending, then id.
    shown.sort(key=lambda td: td[1].id)
    shown.sort(key=lambda td: str(td[1].meta.get("date") or ""), reverse=True)
    shown.sort(key=lambda td: (-td[0], td[1].kind != "policy"))
    limit = max(0, args.limit)
    cut = len(shown) - limit if limit else 0
    for _, d in shown[:limit or None]:
        print(_line(d))
    if cut > 0:
        print(f"({cut} more: --limit 0 for all)", file=sys.stderr)
    _kind_note(hidden, wanted)
    return 0 if shown else 1


# [... lines 457-689 cut: show, check, new, record (drafting rulings from a decision page answer), argparse ...]
