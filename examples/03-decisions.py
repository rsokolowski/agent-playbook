#!/usr/bin/env python3
# Full file: source scripts/decisions.py in the private Umiesz repo, as of 2026-11-18. Internal hostnames, paths and logins redacted.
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


def canonical_scope(tag: str) -> str:
    """The tag an alias stands for; anything else passes through unchanged."""
    return SCOPE_ALIASES.get(tag, tag)


# --- prose amendments -------------------------------------------------------
# A file may say "This supersedes X" in prose while its `amends` field stays
# silent; `prose_amends` finds those so `validate` can demand the field.

_ID = r"\d{4}-\d{2}-\d{2}-[a-z0-9][a-z0-9-]*"
_ID_RE = re.compile(r"(?<![\w-])(" + _ID + r")(?![\w-])")
AMEND_VERBS = ("amends", "supersedes", "replaces", "narrows", "extends", "refines", "clarifies",
               "corrects", "overrides", "overrules", "reverses", "generalises", "generalizes")
# A clause whose subject is this ruling: the verb opens a sentence, clause or bullet, optionally after
# "This"/"It"/"This ruling" and an adverb, optionally in bold or italics.
_AMEND_CLAUSE_RE = re.compile(
    r"(?:^|(?<=[.;:!?)])\s+|^\s*[-*]\s+|\n)\s*(?:\*\*|\*|_)?"
    r"(?:(?:this|it)(?:\s+ruling)?\s+)?(?:(?:also|partially|only|further)\s+)?"
    r"(?P<verb>" + "|".join(AMEND_VERBS) + r")\b(?:\*\*|\*|_)?(?P<rest>[^.;\n]*)",
    re.IGNORECASE | re.MULTILINE)
# Cut at a coordinated clause that does not itself start with an id.
_AMEND_COORD_RE = re.compile(r",\s+(?:and|but)\s+(?![`'\"]?\d{4}-\d{2}-\d{2}-)")


def prose_amends(decision: "Decision", known_ids) -> List[Tuple[str, str]]:
    """``(verb, id)`` pairs the ruling line or body claims in prose.

    Only a clause whose subject is this ruling counts ("This supersedes X");
    prose whose subject is another ruling ("Amended 2026-10-11: X replaces
    ...") does not, nor does the passive ("is superseded by X"). Ids that are
    not in the registry are ignored here.
    """
    text = decision.ruling + "\n" + decision.body
    pairs: List[Tuple[str, str]] = []
    own = decision.id
    for match in _AMEND_CLAUSE_RE.finditer(text):
        rest = re.sub(r"\([^()]*\)", "", match.group("rest"))
        rest = _AMEND_COORD_RE.split(rest)[0]
        for m in _ID_RE.finditer(rest):
            did = m.group(1)
            if did in known_ids and did != own:
                pairs.append((match.group("verb").lower(), did))
    return pairs


@dataclass
class Decision:
    path: Path
    meta: Dict[str, object]
    body: str
    errors: List[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        return str(self.meta.get("id") or self.path.stem)

    @property
    def status(self) -> str:
        return str(self.meta.get("status") or "")

    @property
    def scope(self) -> List[str]:
        value = self.meta.get("scope")
        return value if isinstance(value, list) else []

    @property
    def ruling(self) -> str:
        return str(self.meta.get("ruling") or "")

    @property
    def kind(self) -> str:
        """A ruling written before `kind` existed reads as policy."""
        return str(self.meta.get("kind") or "policy")

    @property
    def subject(self) -> str:
        return str(self.meta.get("subject") or "")

    @property
    def ruled_by(self) -> str:
        """Who ruled; a ruling dated before RULED_BY_FROM and silent on it was
        the owner's. Empty when a later ruling omits it (`check` fails it)."""
        value = str(self.meta.get("ruled_by") or "")
        if value:
            return value
        return OWNER if str(self.meta.get("date") or "") < RULED_BY_FROM.isoformat() else ""


def _parse_value(key: str, raw: str):
    raw = raw.strip()
    if key in LIST_KEYS:
        if not (raw.startswith("[") and raw.endswith("]")):
            raise ValueError(f"{key} must be a [list]")
        inner = raw[1:-1].strip()
        return [v.strip() for v in inner.split(",") if v.strip()] if inner else []
    return raw


def parse(path: Path) -> Decision:
    text = path.read_text(encoding="utf-8")
    decision = Decision(path=path, meta={}, body="")
    if not text.startswith("---\n"):
        decision.errors.append("no frontmatter (file must start with ---)")
        return decision
    end = text.find("\n---\n", 4)
    if end < 0:
        decision.errors.append("unterminated frontmatter")
        return decision
    for lineno, line in enumerate(text[4:end].splitlines(), start=2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, sep, raw = line.partition(":")
        key = key.strip()
        if not sep or not key:
            decision.errors.append(f"line {lineno}: not `key: value`")
            continue
        if key in decision.meta:
            decision.errors.append(f"line {lineno}: duplicate key {key}")
        try:
            decision.meta[key] = _parse_value(key, raw)
        except ValueError as exc:
            decision.errors.append(f"line {lineno}: {exc}")
    decision.body = text[end + 5:].strip()
    return decision


def load_all(directory: Path = DECISIONS_DIR) -> List[Decision]:
    if not directory.is_dir():
        return []
    return [parse(p) for p in sorted(directory.glob("*.md")) if p.name != "README.md"]


def validate(decisions: List[Decision], repo_root: Path = REPO_ROOT, today: Optional[_dt.date] = None,
             warnings: Optional[List[str]] = None) -> List[str]:
    """Every problem as ``<file>: <message>``; empty when the registry is sound.
    A missing ``kind`` goes to ``warnings`` before KIND_GRACE_UNTIL."""
    problems: List[str] = []
    by_id = {d.id: d for d in decisions}
    in_grace = (today or _dt.date.today()) < KIND_GRACE_UNTIL
    for d in decisions:
        where = d.path.name
        problems += [f"{where}: {e}" for e in d.errors]
        for key in REQUIRED:
            if key == "kind" and not d.meta.get(key):
                if not in_grace:
                    problems.append(f"{where}: {MISSING_KIND}")
                elif warnings is not None:
                    warnings.append(f"{where}: {MISSING_KIND}")
            elif not d.meta.get(key):
                problems.append(f"{where}: missing {key}")
        for key in d.meta:
            if key not in KNOWN:
                problems.append(f"{where}: unknown key {key}")
        if not ID_RE.match(d.id):
            problems.append(f"{where}: id {d.id!r} is not YYYY-MM-DD-lowercase-slug")
        if d.path.stem != d.id:
            problems.append(f"{where}: file name must be {d.id}.md")
        date = str(d.meta.get("date") or "")
        try:
            _dt.date.fromisoformat(date)
        except ValueError:
            problems.append(f"{where}: date {date!r} is not YYYY-MM-DD")
        if date and not d.id.startswith(date):
            problems.append(f"{where}: id must start with its date {date}")
        if d.status not in STATUSES:
            problems.append(f"{where}: status must be one of {', '.join(STATUSES)}")
        for tag in d.scope:
            if not TAG_RE.match(tag):
                problems.append(f"{where}: scope tag {tag!r} must be lowercase-hyphenated")
        source = str(d.meta.get("source") or "")
        if source and not SOURCE_RE.match(source):
            problems.append(f"{where}: source {source!r} must be chat | page:<dir> | issue:<n> | pr:<n> | doc:<path>")
        if source.startswith("doc:") and not (repo_root / source[4:].split("#")[0]).exists():
            problems.append(f"{where}: source doc {source[4:]} does not exist")
        if len(d.ruling) > RULING_MAX:
            problems.append(f"{where}: ruling is {len(d.ruling)} chars (max {RULING_MAX}); move detail to the body")
        successor = str(d.meta.get("superseded_by") or "")
        if d.status == "superseded":
            if not successor:
                problems.append(f"{where}: status superseded needs superseded_by")
            elif successor not in by_id:
                problems.append(f"{where}: superseded_by {successor} does not exist")
            elif d.id not in (by_id[successor].meta.get("supersedes") or []):
                problems.append(f"{where}: {successor} must list {d.id} in supersedes")
        elif successor:
            problems.append(f"{where}: superseded_by set but status is {d.status}")
        for old in d.meta.get("supersedes") or []:
            if old not in by_id:
                problems.append(f"{where}: supersedes {old} which does not exist")
            elif by_id[old].status != "superseded" or by_id[old].meta.get("superseded_by") != d.id:
                problems.append(f"{where}: {old} must be status superseded with superseded_by {d.id}")
        if d.meta.get("kind") and d.kind not in KINDS:
            problems.append(f"{where}: kind must be one of {', '.join(KINDS)}")
        if d.kind == "pick" and not d.subject:
            problems.append(f"{where}: a pick needs subject")
        if d.kind == "policy" and d.subject:
            problems.append(f"{where}: subject is only for picks")
        ruled_by = str(d.meta.get("ruled_by") or "")
        if ruled_by and ruled_by not in RULED_BY_VALUES:
            problems.append(f"{where}: ruled_by {ruled_by!r} must be one of {', '.join(RULED_BY_VALUES)} "
                            "(RULERS in scripts/decisions.py)")
        elif not d.ruled_by:
            problems.append(f"{where}: missing ruled_by: the login of whoever ruled "
                            f"({', '.join(RULERS)}), or {AGENT_RULER} (docs/decisions/README.md)")
        if d.subject and len(d.subject) > SUBJECT_MAX:
            problems.append(f"{where}: subject must be one line of at most {SUBJECT_MAX} characters")
        for tag in d.scope:
            if tag in SCOPE_ALIASES:
                problems.append(f"{where}: scope tag {tag!r} is an alias; write '{SCOPE_ALIASES[tag]}'")
        amends = d.meta.get("amends") or []
        superseded_ids = set(d.meta.get("supersedes") or [])
        seen_amends = set()
        for old in amends:
            if old == d.id:
                problems.append(f"{where}: amends itself")
            elif old not in by_id:
                problems.append(f"{where}: amends {old} which does not exist")
            if old in superseded_ids:
                problems.append(f"{where}: amends {old} which is also in supersedes")
            if old in seen_amends:
                problems.append(f"{where}: amends {old} twice")
            seen_amends.add(old)
        for verb, did in prose_amends(d, set(by_id)):
            if did not in seen_amends and did not in superseded_ids:
                problems.append(f"{where}: body says it {verb} {did} but neither amends nor supersedes lists it")
        for path in d.meta.get("enforced_by") or []:
            if not (repo_root / path).exists():
                problems.append(f"{where}: enforced_by {path} does not exist")
    return problems


def render(meta: Dict[str, object], body: str) -> str:
    order = ["id", "date", "status", "kind", "subject", "scope", "source", "ruled_by", "ruling", "supersedes",
             "superseded_by", "amends", "enforced_by"]
    lines = ["---"]
    for key in order:
        if key not in meta or meta[key] in (None, "", []):
            continue
        value = meta[key]
        if isinstance(value, list):
            value = "[" + ", ".join(value) + "]"
        lines.append(f"{key}: {value}")
    lines.append("---")
    return "\n".join(lines) + "\n\n" + body.strip() + "\n"


def _one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------

def _line(d: Decision) -> str:
    flag = "" if d.status == "active" else f" [{d.status}]"
    pick = f" [pick: {d.subject}]" if d.kind == "pick" else ""
    ruler = f" [ruled by {d.ruled_by}]" if d.ruled_by != OWNER else ""
    return f"{d.id}{flag}{pick}{ruler}  {d.ruling}"


def _kind_wanted(args) -> str:
    """``policy`` | ``pick`` | ``any`` — the kind the user asked to see."""
    if getattr(args, "kind", None):
        return args.kind
    return "any" if getattr(args, "all", False) else "policy"


def _kind_note(hidden: int, wanted: str) -> None:
    if hidden:
        other = "policies" if wanted == "pick" else "picks"
        print(f"(+{hidden} {other} not shown: --kind any or --all)", file=sys.stderr)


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


def cmd_show(args) -> int:
    directory = Path(args.dir)
    path = directory / f"{args.id}.md"
    if not path.is_file():
        print(f"no decision {args.id}", file=sys.stderr)
        return 1
    print(path.read_text(encoding="utf-8"), end="")
    amenders = [d for d in load_all(directory) if args.id in (d.meta.get("amends") or [])]
    if amenders:
        amenders.sort(key=lambda d: (str(d.meta.get("date") or ""), d.id), reverse=True)
        print("\namended by:")
        for d in amenders:
            print(f"  {_line(d)}")
    return 0


def cmd_check(args) -> int:
    found = load_all(Path(args.dir))
    warnings: List[str] = []
    problems = validate(found, warnings=warnings)
    for w in warnings:
        print(f"warning: {w} (fails from {KIND_GRACE_UNTIL})", file=sys.stderr)
    for p in problems:
        print(p, file=sys.stderr)
    if not problems:
        print(f"ok: {len(found)} decisions")
    return 1 if problems else 0


def _write_new(meta: Dict[str, object], body: str, directory: Path) -> Optional[Path]:
    path = directory / f"{meta['id']}.md"
    if path.exists():
        print(f"exists: {path} — a changed ruling is a NEW decision that supersedes it", file=sys.stderr)
        return None
    directory.mkdir(parents=True, exist_ok=True)
    path.write_text(render(meta, body), encoding="utf-8")
    return path


def _id_list(raw: str) -> List[str]:
    return [t.strip() for t in raw.split(",") if t.strip()]


def _scope_arg(raw: str) -> List[str]:
    """Scope tags as written to a file: aliases folded, duplicates dropped."""
    return list(dict.fromkeys(canonical_scope(t.strip()) for t in raw.split(",") if t.strip()))


def cmd_new(args) -> int:
    if args.kind not in KINDS:
        print(f"kind must be one of {', '.join(KINDS)}", file=sys.stderr)
        return 2
    if args.kind == "pick" and not args.subject:
        print("a pick needs --subject", file=sys.stderr)
        return 2
    if args.kind == "policy" and args.subject:
        print("--subject is only for picks", file=sys.stderr)
        return 2
    ruling = _one_line(Path(args.ruling_file).read_text(encoding="utf-8"))
    body = Path(args.body_file).read_text(encoding="utf-8") if args.body_file else "TODO: why, and where the ruling stops."
    meta = {"id": args.id, "date": args.id[:10], "status": "active", "kind": args.kind,
            "scope": _scope_arg(args.scope), "source": args.source, "ruled_by": args.ruled_by,
            "ruling": ruling,
            "supersedes": _id_list(args.supersedes) if args.supersedes else [],
            "amends": _id_list(args.amends) if args.amends else []}
    if args.subject:
        meta["subject"] = args.subject
    path = _write_new(meta, body, Path(args.dir))
    if path is None:
        return 1
    print(path)
    return 0


def _load_builder():
    path = REPO_ROOT / "scripts" / "decision_page" / "build.py"
    spec = importlib.util.spec_from_file_location("decision_page_build", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def drafts_from_page(page: dict, verdicts: Dict[str, dict], scope: List[str],
                     today: str, kind: Optional[str] = None,
                     subject: Optional[str] = None, *, ruled_by: str) -> List[tuple]:
    """``(meta, body)`` per decided item of a ``ruling`` or ``choice`` page.

    Art, audio and UI pages pick assets for one case; they are not rulings
    future work has to obey, so they are refused rather than recorded. A
    ``ruling`` page records kind ``policy``, a ``choice`` page kind ``pick``;
    an explicit ``kind`` wins over that default.
    """
    page_kind = page.get("kind")
    if page_kind not in ("ruling", "choice"):
        raise ValueError(f"a {page_kind} page picks assets, not rulings — nothing to record")
    if kind is None:
        kind = "pick" if page_kind == "choice" else "policy"
    page_dir = str(page.get("dir") or page.get("slug") or "")
    slug = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", page_dir) or str(page.get("slug"))
    drafts = []
    for item in page.get("items") or []:
        rec = verdicts.get(item["id"]) or {}
        key = rec.get("verdict")
        if not key:
            continue
        options = {o["key"]: o for o in item.get("options") or []}
        chosen = options.get(key) or {"key": key}
        question = _one_line(item.get("question") or item.get("prompt") or page.get("question") or "")
        label = _one_line(chosen.get("label") or key)
        note = _one_line(rec.get("note") or "")
        ruling = f"{label}." if not note else f"{label} ({note})."
        item_slug = re.sub(r"[^a-z0-9-]+", "-", f"{slug}-{item['id']}".lower()).strip("-")
        body = [f"**Question:** {question}", "", f"**Chosen:** `{key}` — {label}"]
        if chosen.get("outcome"):
            body.append(f"\n**Outcome promised:** {_one_line(chosen['outcome'])}")
        if note:
            body.append(f"\n**Ruler's note:** {note}")
        rejected = [f"- `{k}` — {_one_line(o.get('label') or '')}" for k, o in options.items() if k != key]
        if rejected:
            body += ["", "**Rejected:**", *rejected]
        if item.get("recommendation"):
            agreed = "followed" if item["recommendation"] == key else "overruled"
            body.append(f"\nAgent recommended `{item['recommendation']}` ({agreed}): {_one_line(item.get('reason') or '')}")
        meta = {"id": f"{today}-{item_slug}", "date": today, "status": "active", "kind": kind,
                "scope": scope, "source": f"page:{page_dir}", "ruled_by": ruled_by, "ruling": ruling}
        if subject:
            meta["subject"] = subject
        drafts.append((meta, "\n".join(body)))
    return drafts


def cmd_record(args) -> int:
    builder = _load_builder()
    try:
        page = builder.load_page_payload(Path(args.page))
    except (OSError, ValueError) as exc:
        print(f"cannot load page {args.page}: {exc}", file=sys.stderr)
        return 1
    verdicts = json.loads(Path(args.verdicts).read_text(encoding="utf-8"))
    today = args.date or _dt.date.today().isoformat()
    kind = args.kind or ("pick" if page.get("kind") == "choice" else "policy")
    if kind == "pick" and not args.subject:
        print("a pick needs --subject", file=sys.stderr)
        return 2
    if kind == "policy" and args.subject:
        print("--subject is only for picks", file=sys.stderr)
        return 2
    try:
        drafts = drafts_from_page(page, verdicts, _scope_arg(args.scope), today, kind=kind,
                                  subject=args.subject, ruled_by=args.ruled_by)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if not drafts:
        print("no decided items in the verdicts", file=sys.stderr)
        return 1
    rc = 0
    for meta, body in drafts:
        path = _write_new(meta, body, Path(args.dir))
        if path is None:
            rc = 1
        else:
            print(path)
    print("Now reword each `ruling:` as one standing rule (what to do from now on), "
          "then run scripts/decisions.py check.", file=sys.stderr)
    return rc


def _add_ruled_by(p: argparse.ArgumentParser, choices, who: str) -> None:
    p.add_argument("--ruled-by", required=True, choices=choices,
                   help=f"login of {who} (never the account that commits the file)")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("list", help="one line per active policy (picks need --kind pick)")
    p.add_argument("--scope")
    p.add_argument("--kind", choices=("policy", "pick", "any"), help="default: policy, or any with --all")
    p.add_argument("--all", action="store_true", help="include superseded and retired")
    p.add_argument("--dir", default=str(DECISIONS_DIR))
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("search", help="decisions matching ALL terms, best first (exit 1 on none)")
    p.add_argument("terms", nargs="+")
    p.add_argument("--kind", choices=("policy", "pick", "any"), help="default: any (policy ranked first)")
    p.add_argument("--all", action="store_true")
    p.add_argument("--limit", type=int, default=20, help="0 = no limit")
    p.add_argument("--dir", default=str(DECISIONS_DIR))
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("show", help="print one decision")
    p.add_argument("id")
    p.add_argument("--dir", default=str(DECISIONS_DIR))
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("check", help="validate every file (CI)")
    p.add_argument("--dir", default=str(DECISIONS_DIR))
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("new", help="write a decision from a ruling given in chat or an issue")
    p.add_argument("--id", required=True)
    p.add_argument("--kind", required=True, choices=KINDS)
    p.add_argument("--subject", help="what the pick was chosen for (picks only)")
    p.add_argument("--scope", required=True)
    p.add_argument("--source", default="chat")
    _add_ruled_by(p, RULED_BY_VALUES, "whoever ruled, or agent when no person stated it")
    p.add_argument("--ruling-file", required=True, help="file holding the one-line ruling (non-ASCII safe)")
    p.add_argument("--body-file")
    p.add_argument("--supersedes")
    p.add_argument("--amends", help="comma-separated ids this ruling narrows or extends")
    p.add_argument("--dir", default=str(DECISIONS_DIR))
    p.set_defaults(func=cmd_new)

    p = sub.add_parser("record", help="draft decisions from a ruling/choice page's parsed answer")
    p.add_argument("--page", required=True, help="built page dir or manifest.json")
    p.add_argument("--verdicts", required=True, help="JSON from `build.py parse --page`")
    p.add_argument("--kind", choices=KINDS, help="default: policy from a ruling page, pick from a choice page")
    p.add_argument("--subject", help="what the pick was chosen for (required for picks)")
    _add_ruled_by(p, RULERS, "whoever answered the page; a page always has a person behind it")
    p.add_argument("--scope", required=True)
    p.add_argument("--date", help="override today (tests)")
    p.add_argument("--dir", default=str(DECISIONS_DIR))
    p.set_defaults(func=cmd_record)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
