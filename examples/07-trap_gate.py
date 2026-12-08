#!/usr/bin/env python3
# Full file: source `automation/memory/trap_gate.py` in the private Umiesz repo, origin/main 8bc60efa4e (2026-12-08). Hostnames, internal paths and logins redacted.
"""Refuse a playbook proposal whose NEW trap is over the size cap.

    python3 automation/memory/trap_gate.py --body-file <proposal> [--playbook <PLAYBOOK.md>]

Called by `automation/qa-validator/gh.sh mint-followup`, which is the only way
the QA validator (and the QA reviewer) propose an edit to
`automation/qa-validator/PLAYBOOK.md`: the body file carries the exact proposed
text. Owner ruling 2026-09-09 (art-audit WORKPLAN rule 87): a NEW trap is at
most `MAX_NEW_TRAP_CHARS` characters — one rule, one checkable datum, one
`(date, #ref)` — because the playbook regrew ~13 KB/day on ~900-char traps
against a schema that asks for three lines. A refinement of an existing lesson
is proposed as a REPLACEMENT of that trap's lines and keeps its number, so it
is not new here and is not measured: the label decides, and the labels that
already exist come from `--playbook`. A trap is measured to its first blank
line (`check_schema.proposal_trap_text`), because the reasoning the skills ask
for follows the proposed text in the same body and is not part of the trap.

This is the gate at the SOURCE (the lesson is cut while the writer still has
the context to cut it well). The same rule is enforced on the PR that would
land it by `check_schema.py --base <ref>` — the constant, the parser and the
message all live there, so the two gates cannot drift apart.

Exit 0 = every new trap in the body is within the cap (or the body proposes no
new trap at all); 1 = at least one is over, each printed on its own line; 2 =
the body file is unreadable. A missing/unreadable `--playbook` is NOT fatal:
it prints a warning and passes, because refusing to record a lesson at 3 a.m.
over a path problem is worse than letting the PR gate catch the size.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

def _load_check_schema():
    """Import the sibling checker. Any failure here is rc 2, never rc 1.

    Loaded inside a function so the failure travels through `main`'s exit-code
    contract: at module scope a missing or broken check_schema.py exits 1, and
    gh.sh reads rc 1 as "your trap is too long".
    """
    spec = importlib.util.spec_from_file_location(
        "check_schema", Path(__file__).resolve().parent / "check_schema.py"
    )
    if spec is None or spec.loader is None:
        raise ImportError("check_schema.py is not importable next to trap_gate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--body-file", required=True, help="the proposed edit, as filed")
    ap.add_argument(
        "--playbook",
        default=str(Path(__file__).resolve().parents[2]
                    / "automation/qa-validator/PLAYBOOK.md"),
        help="PLAYBOOK.md whose trap numbers count as already existing",
    )
    args = ap.parse_args()

    check_schema = _load_check_schema()
    body = Path(args.body_file)
    try:
        text = body.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        # ValueError covers UnicodeDecodeError: a body the agent wrote in some
        # other encoding is a read failure, not an oversized trap, and rc 2 is
        # what tells gh.sh to say so.
        print(f"trap-gate: cannot read the body file: {exc}", file=sys.stderr)
        return 2

    playbook = Path(args.playbook)
    try:
        existing = {label for label, _ in check_schema.trap_blocks(playbook.read_text(encoding="utf-8"))}
    except (OSError, ValueError) as exc:
        # ValueError covers UnicodeDecodeError, as above: a playbook this gate
        # cannot read is the documented fail-open path, not an exit 1 that
        # gh.sh would report as an oversized trap.
        print(
            f"trap-gate: WARNING: unreadable playbook at {playbook} ({exc}) — the "
            f"{check_schema.MAX_NEW_TRAP_CHARS}-char cap on a new trap is not checked here; "
            f"the PR gate (check_schema.py --base) still applies",
            file=sys.stderr,
        )
        return 0

    problems = check_schema.new_trap_problems(existing, text, first_paragraph_only=True)
    for problem in problems:
        # The body file is not the playbook; say where the text actually is.
        print(problem.replace(f"{check_schema.PLAYBOOK}:", f"{body}:"), file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - a crashing gate must not read as a refusal
        # rc 1 means "this trap is too long" to gh.sh. An unhandled exception
        # would exit 1 as well and send the author hunting for a size problem
        # that does not exist, so every other failure leaves as rc 2.
        print(f"trap-gate: crashed: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(2)
