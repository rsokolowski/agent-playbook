#!/usr/bin/env python3
# Full file: source backend/scripts/assets/tts_qa_bench.py in the private Umiesz repo, as of 2026-10-10. Internal hostnames, paths and logins redacted.
"""Measure, on evidence, what a change of Whisper would do to the QA verdicts.

Written to decide whether the QA model should move above `medium`; it did
(large-v3, now served by the shared gpu-services API — decision
2026-10-10-gpu-services-shared). `run` transcribes through that service, so
today the harness answers the same question for a change THERE: the worker
moved to the other card or engine, or swapped to a turbo model. Run it before
and after the change on the same sample and compare.

A bigger transcriber is not free and it is not obviously safe. It is tempting
because a WEAK one costs real money: a false mismatch makes `generate_tts` buy
a turbo take, and a passing turbo take then DISPLACES the better `eleven_v3`
recording as the serving audio (owner ruling #208). `small` did that ~124 times
on the 2026-08 corpus. So the pull upwards is genuine.

The risk runs the other way and is the reason this harness exists. A model that
hears the corpus DIFFERENTLY — not necessarily better — invents mismatches on
clips that pass today, and every invented mismatch refills the owner's review
queue and buys another turbo take. The deciding number is therefore not "does
the big model fix the survivors" but:

    of the clips that are `ok` today, how many does the candidate flip to
    `mismatch`?

Two things make runs comparable and both are pinned here:

  * the SAMPLE. `sample` writes a stratified draw of currently-`ok` records to
    a JSON file from a fixed seed. Commit that file, or re-derive it from the
    same ledger with the same seed, and every model is judged on exactly the
    same clips. Comparing flip rates across different draws is meaningless at
    the rates that matter (a percent or two).
  * the COMPARISON. Verdicts are re-judged with `tts_qa.judge` at the same
    threshold the pipeline uses, so a flip is a flip for the reason the
    pipeline would flip it — never a difference in normalisation. `tts_qa`'s
    NORMALISER_VERSION is recorded in the output for the same reason.

ALWAYS KEEP A CONTROL RUN of the configuration you are replacing, on the same
sample. The stored verdicts in the ledger were made by a MIX of models and
engines, so "flips against the ledger" overstates every candidate's flip rate
by whatever the control itself would flip. The number that decides is the
candidate's flip rate MINUS the control's on the identical sample.

Read-only. It never writes the ledger, never calls ElevenLabs, never approves
anything. Point `--manifest` at a COPY of the live manifest; clips are read in
place.

Usage
-----
    # once — pin the sample (commit the file, or keep it beside the results)
    python tts_qa_bench.py sample --manifest /tmp/manifest.json \\
        --out sample.json --size 180

    # per service configuration: before the change (the control) and after
    python tts_qa_bench.py run --sample sample.json --clip-root DIR \\
        --out run-before.json
    python tts_qa_bench.py run --sample sample.json --clip-root DIR \\
        --out run-after.json

    # side-by-side flip rates and speed
    python tts_qa_bench.py report run-*.json

`run` also re-transcribes any records the sample marks `probe: true` — the
clips already in the owner's queue — so one pass answers both questions: what
the candidate BREAKS, and what it FIXES. Needs GPU_API_* (docs/GPU_SERVICES.md).
"""
import argparse
import json
import random
import resource
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent))

import tts_ledger  # noqa: E402
import tts_qa  # noqa: E402

#: Fixed, so two samples drawn on different boxes from the
#: same ledger are the same clips. Change it and every previous run is
#: incomparable — draw a new sample file instead.
SEED = 20260821

#: Character-length buckets. Long clips are not a cosmetic stratum: the
#: substituted-number failures the QA exists to catch, and the false mismatches
#: it must not invent, both concentrate in the long digit-list prompts, so `xl`
#: gets a floor rather than its proportional share.
_BUCKETS = ((20, "xs"), (60, "s"), (140, "m"), (300, "l"))
_XL_FLOOR = 10
_FLOOR = 2


def bucket(chars: int) -> str:
    for limit, name in _BUCKETS:
        if chars <= limit:
            return name
    return "xl"


def _clip_root(args) -> Path:
    """Where the clips live: beside the manifest unless told otherwise.

    The manifest is always a COPY (of the live ledger) while the clips are read
    in place, so the two are usually NOT in the same directory and `--clip-root`
    is the normal case, not the exception.
    """
    return Path(args.clip_root) if args.clip_root else Path(args.manifest).parent


def _records(manifest: Path, clip_root: Path):
    for slug, key, rec in tts_ledger.Ledger.load(str(manifest)).entries():
        qa = rec.get("qa") or {}
        path = clip_root / rec["file"]
        if not path.exists():
            continue
        yield slug, key, rec, qa, path


def cmd_sample(args) -> int:
    """Draw the stratified sample of currently-`ok` clips, plus the probe set."""
    clip_root = _clip_root(args)
    ok, probes = [], []
    for slug, key, rec, qa, path in _records(Path(args.manifest), clip_root):
        row = {"slug": slug, "key": key, "file": rec["file"], "text": rec["text"],
               "chars": len(rec["text"]), "ledger_status": qa.get("status"),
               "ledger_model": qa.get("model"),
               "ledger_transcript": qa.get("transcript"),
               "ledger_distance": qa.get("distance")}
        if qa.get("status") == "ok":
            row["bucket"] = bucket(row["chars"])
            # The old transcript is context for a probe and dead weight on 200
            # sample rows — the sample file is committed so that every run,
            # on any box, judges the identical clips.
            row.pop("ledger_transcript", None)
            ok.append(row)
        elif qa.get("status") == "mismatch" and not qa.get("owner_verdict"):
            # Still in the owner's queue: what a bigger model might FIX.
            row["bucket"] = bucket(row["chars"])
            row["probe"] = True
            probes.append(row)

    by = defaultdict(list)
    for row in ok:
        by[(row["slug"], row["bucket"])].append(row)

    rng = random.Random(SEED)
    picked = []
    for stratum, rows in sorted(by.items()):
        floor = _XL_FLOOR if stratum[1] == "xl" else _FLOOR
        n = min(len(rows), max(floor, round(args.size * len(rows) / len(ok))))
        picked.extend(rng.sample(rows, n))
    rng.shuffle(picked)

    out = {"seed": SEED, "target_size": args.size,
           "normaliser_version": tts_qa.NORMALISER_VERSION,
           "ok_pool": len(ok), "sample": picked, "probes": probes}
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"ok pool {len(ok)} → sample {len(picked)}, probes {len(probes)}")
    print(" by slug:  ", dict(Counter(r["slug"] for r in picked)))
    print(" by bucket:", dict(Counter(r["bucket"] for r in picked)))
    print(f"wrote {args.out}")
    return 0


def cmd_run(args) -> int:
    """Re-transcribe the sample (and the probes) on the service and re-judge."""
    # The service is asked (and announced) up front, exactly as the QA pass
    # does it, so the run JSON records which model and engine the numbers were
    # measured on.
    load_dotenv(Path(__file__).parents[2] / ".env")
    service = tts_qa.connect()
    print(f"whisper: {service.compute} model={service.model} workers={args.workers}")
    spec = json.loads(Path(args.sample).read_text())
    clip_root = Path(args.clip_root)
    if not clip_root.exists():
        raise SystemExit(f"--clip-root does not exist: {clip_root}")
    rows = list(spec["sample"]) + list(spec.get("probes") or [])

    lock = threading.Lock()
    done = [0]
    started = time.time()

    def one(row):
        path = clip_root / row["file"]
        t0 = time.time()
        try:
            transcript = tts_qa.transcribe(path, service.model)
        except tts_qa.GpuError as exc:
            # One transient service error must not lose the run; the row is
            # kept, marked, and left out of the rates (`_summarise`). A model
            # or engine swap (ModelChanged) still ends it: the run would mix two.
            print(f"  ERROR {row['file']}: {exc}", flush=True)
            return {**row, "error": str(exc), "new_status": "error"}
        elapsed = time.time() - t0
        verdict = tts_qa.judge(row["text"], transcript, args.threshold)
        with lock:
            done[0] += 1
            if done[0] % 20 == 0:
                print(f"  {done[0]}/{len(rows)} "
                      f"({(time.time() - started) / done[0]:.2f} s/clip)", flush=True)
        return {**row, "seconds": round(elapsed, 3),
                "audio_seconds": tts_qa.audio_seconds(path),
                "new_status": verdict["status"], "new_transcript": transcript,
                "new_distance": verdict["distance"],
                "new_reason": verdict.get("reason")}

    if args.workers <= 1:
        results = [one(row) for row in rows]
    else:
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            results = list(pool.map(one, rows))
    wall = time.time() - started

    payload = {
        "model": service.model, "workers": args.workers, "threshold": args.threshold,
        "compute": service.compute,
        "normaliser_version": tts_qa.NORMALISER_VERSION,
        "sample_seed": spec.get("seed"), "n": len(rows),
        "wall_seconds": round(wall, 1),
        "seconds_per_clip": round(wall / max(1, len(rows)), 3),
        # Peak RSS of this process. Local-era runs held the model weights here;
        # a service run holds only the client, so compare it across eras with care.
        "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024),
        "results": results,
    }
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=1))
    _summarise(payload)
    print(f"wrote {args.out}")
    return 0


def _summarise(payload) -> dict:
    errors = [r for r in payload["results"] if r.get("error")]
    judged = [r for r in payload["results"] if not r.get("error")]
    sample = [r for r in judged if not r.get("probe")]
    probes = [r for r in judged if r.get("probe")]
    flips = [r for r in sample if r["new_status"] == "mismatch"]
    cleared = [r for r in probes if r["new_status"] == "ok"]
    return {
        "model": payload["model"], "workers": payload["workers"],
        "compute": payload.get("compute", "cpu:int8"),
        "n": len(sample), "flips": len(flips),
        "flip_rate": (len(flips) / len(sample)) if sample else 0.0,
        "probes": len(probes), "probes_cleared": len(cleared),
        "s_per_clip": payload["seconds_per_clip"],
        "peak_rss_mb": payload["peak_rss_mb"],
        "flip_rows": flips, "cleared_rows": cleared, "errors": len(errors),
    }


def _warn_on_mixed_normalisers(paths, payloads) -> bool:
    """Say so, loudly, when the runs were not judged by the same normaliser.

    Every run records `tts_qa.NORMALISER_VERSION`, and until now nothing read
    it back. A normaliser change moves verdicts BY ITSELF — the Roman-numeral
    pass alone cleared 53 clips — so a flip rate measured under one version and
    compared against another credits (or blames) the MODEL for work the
    comparison did. The table below is the whole decision, so the warning goes
    above it rather than into a log.
    """
    versions = [payload.get("normaliser_version") for payload in payloads]
    today = tts_qa.NORMALISER_VERSION
    if set(versions) <= {today}:
        return False
    if len(set(versions)) > 1:
        print(f"WARN: these runs were judged by DIFFERENT normaliser versions "
              f"(today's is v{today}) — their flip rates are not comparable "
              f"with each other; re-run the older ones before deciding.")
    else:
        print(f"WARN: every run here was judged by an older normaliser than "
              f"today's v{today} — they compare with each other, but not with "
              f"a verdict the pipeline would reach now.")
    for path, version in zip(paths, versions):
        mark = " " if version == today else "*"
        named = f"v{version}" if version is not None else "unrecorded"
        print(f"  {mark} normaliser {named}  {path}")
    return True


def cmd_report(args) -> int:
    """Print the side-by-side table the decision is actually made on."""
    payloads = [json.loads(Path(p).read_text()) for p in args.runs]
    summaries = [_summarise(payload) for payload in payloads]
    _warn_on_mixed_normalisers(args.runs, payloads)
    head = (f"{'model':<18}{'engine':<20}{'w':>3}{'n':>6}{'flips':>7}{'flip %':>9}"
            f"{'probes ok':>11}{'s/clip':>9}{'peak RSS':>10}")
    print(head)
    print("-" * len(head))
    for s in summaries:
        if s["errors"]:
            print(f"WARN: {s['model']} run has {s['errors']} row(s) the service failed "
                  f"on — left out of n; re-run before deciding on a close call.")
    for s in summaries:
        print(f"{s['model']:<18}{s['compute']:<20}{s['workers']:>3}{s['n']:>6}{s['flips']:>7}"
              f"{100 * s['flip_rate']:>8.1f}%{s['probes_cleared']:>7}/{s['probes']:<3}"
              f"{s['s_per_clip']:>9.2f}{s['peak_rss_mb']:>8} MB")
    print("\nA candidate's REAL flip rate is its own minus the control run's "
          "on this same sample — the ledger's `ok` verdicts were made by a mix "
          "of models and engines.")
    if args.verbose:
        for s in summaries:
            for row in s["flip_rows"]:
                print(f"\n[{s['model']}] FLIP ok→mismatch  {row['file']}"
                      f"  reason={row['new_reason']} d={row['new_distance']}")
                print(f"  said : {row['text'][:300]}")
                print(f"  heard: {row['new_transcript'][:300]}")
            for row in s["cleared_rows"]:
                print(f"\n[{s['model']}] CLEARED mismatch→ok  {row['file']}")
                print(f"  heard: {row['new_transcript'][:300]}")
    return 0


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("sample", help="draw the stratified sample (do this once)")
    s.add_argument("--manifest", required=True,
                   help="a COPY of the live manifest.json — never the live file")
    s.add_argument("--clip-root", default=None,
                   help="directory the ledger's `file` paths are relative to "
                        "(default: the manifest's own directory)")
    s.add_argument("--out", default="qa-bench-sample.json")
    s.add_argument("--size", type=int, default=180,
                   help="target sample size before the per-stratum floors (default 180)")
    s.set_defaults(func=cmd_sample)

    r = sub.add_parser("run", help="re-transcribe the sample on the Whisper service")
    r.add_argument("--sample", required=True)
    r.add_argument("--clip-root", required=True,
                   help="directory the ledger's `file` paths are relative to")
    r.add_argument("--workers", type=int, default=4,
                   help="concurrent requests to the service (default 4)")
    r.add_argument("--threshold", type=float, default=0.85)
    r.add_argument("--out", required=True)
    r.set_defaults(func=cmd_run)

    q = sub.add_parser("report", help="side-by-side flip rate / speed / RAM")
    q.add_argument("runs", nargs="+")
    q.add_argument("--verbose", action="store_true",
                   help="print every flipped and every cleared clip in full")
    q.set_defaults(func=cmd_report)
    return p


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
