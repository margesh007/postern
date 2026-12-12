"""Command line: postern example | check | score | export | verify | reconcile."""

from __future__ import annotations

import argparse
import json
import sys
from importlib import resources
from pathlib import Path

from . import __version__
from .bundle import build_files, write_bundle
from .errors import PosternError
from .manifest import load_manifest, read_json
from .reconcile import reconcile
from .scoring import assess
from .verify import verify_bundle

EXAMPLE = "regional-health.json"


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except PosternError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="postern",
        description="Know you can leave: score how dependent a data and AI estate is on its platform, "
        "and export its meaning, logic and permissions to open formats.",
    )
    p.add_argument("--version", action="version", version=f"postern {__version__}")
    sub = p.add_subparsers(required=True, metavar="command")

    s = sub.add_parser("example", help="print the fictional example estate manifest")
    s.add_argument("--out", help="write to this file instead of printing")
    s.set_defaults(run=cmd_example)

    s = sub.add_parser("check", help="validate an estate manifest and list what it contains")
    s.add_argument("manifest")
    s.set_defaults(run=cmd_check)

    s = sub.add_parser("score", help="score exit readiness layer by layer")
    s.add_argument("manifest")
    s.add_argument("--json", action="store_true", help="print the assessment as JSON")
    s.set_defaults(run=cmd_score)

    s = sub.add_parser("export", help="write the open-format export bundle with hashes and the evidence report")
    s.add_argument("manifest")
    s.add_argument("--out", required=True, help="bundle folder to create")
    s.add_argument("--force", action="store_true", help="replace an existing Postern bundle in that folder")
    s.set_defaults(run=cmd_export)

    s = sub.add_parser("verify", help="check a bundle's hashes, rebuild it and compare, and test its exports")
    s.add_argument("bundle")
    s.add_argument("--json", action="store_true", help="print the result as JSON")
    s.set_defaults(run=cmd_verify)

    s = sub.add_parser("reconcile", help="compare two CSV extracts of a table, row by row and cell by cell")
    s.add_argument("source")
    s.add_argument("target")
    s.add_argument("--key", required=True, help="column that identifies a row")
    s.add_argument("--json", action="store_true", help="print the result as JSON")
    s.set_defaults(run=cmd_reconcile)
    return p


def example_text() -> str:
    return resources.files("postern.examples").joinpath(EXAMPLE).read_text(encoding="utf-8")


def cmd_example(args) -> int:
    text = example_text()
    if args.out:
        Path(args.out).write_bytes(text.encode("utf-8"))
        print(f"wrote {args.out}")
    else:
        sys.stdout.write(text)
    return 0


def cmd_check(args) -> int:
    e = load_manifest(args.manifest)
    counts = [
        ("datasets", e.datasets), ("transforms", e.transforms), ("object types", e.object_types),
        ("link types", e.link_types), ("action types", e.action_types), ("markings", e.markings),
        ("groups", e.groups), ("apps", e.apps), ("AI assets", e.ai),
    ]
    print(f"valid: {e.name}" + (" (fictional example)" if e.fictional else ""))
    for label, items in counts:
        print(f"  {len(items):>4}  {label}")
    return 0


def _bar(score: int | None, width: int = 20) -> str:
    if score is None:
        return ""
    filled = round(score * width / 100)
    return "#" * filled + "." * (width - filled)


def cmd_score(args) -> int:
    a = assess(load_manifest(args.manifest))
    if args.json:
        print(json.dumps(a.to_dict(), indent=2, ensure_ascii=False))
        return 0
    e = a.estate
    print(e.name + (" (fictional example)" if e.fictional else ""))
    print(f"Assessed {e.assessed_on.isoformat()} on {e.platform}")
    print()
    print(f"Exit readiness  {a.overall}/100  {a.band}")
    print()
    print(f"  {'Layer':<28} {'Weight':>6} {'Score':>6}")
    for layer in a.layers:
        score = "n/a" if layer.score is None else str(layer.score)
        print(f"  {layer.label:<28} {layer.weight:>6} {score:>6}  {_bar(layer.score)}")
    c = e.contract
    parts = []
    if c.term_end:
        parts.append(f"term ends {c.term_end.isoformat()} ({a.runway_days} days)")
    parts.append("retrieval window not recorded" if c.retrieval_days is None else f"{c.retrieval_days}-day retrieval window")
    parts.append("exit plan tested" if c.exit_plan_tested else "exit plan never tested")
    print()
    print("Contract: " + "; ".join(parts) + ".")
    blocking = sum(1 for g in a.gaps if g.severity == "blocking")
    print()
    print(f"{len(a.gaps)} gaps ({blocking} blocking, {len(a.gaps) - blocking} major)")
    for g in a.gaps:
        print(f"  {g.severity:<9} {g.asset_id:<28} {g.asset_name}: {g.lost} (rebuild {g.rebuild})")
    print()
    print("A heuristic score, not a certification. Method: docs/scoring.md")
    return 0


def cmd_export(args) -> int:
    estate = load_manifest(args.manifest)
    data = read_json(Path(args.manifest))
    files = build_files(estate, data)
    out = write_bundle(args.out, files, force=args.force)
    a = assess(estate)
    print(f"wrote {len(files)} files to {out}")
    print(f"exit readiness {a.overall}/100 ({a.band}), {len(a.gaps)} gaps")
    print(f"evidence report: {out / 'assessment' / 'report.html'}")
    print(f"check it any time: postern verify {out}")
    return 0


def cmd_verify(args) -> int:
    result = verify_bundle(args.bundle)
    if args.json:
        print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    else:
        for check in result.checks:
            print(f"  {check.status.upper():<5} {check.name:<16} {check.detail}")
        print()
        print("bundle verified" if result.ok else "bundle FAILED verification")
    return 0 if result.ok else 1


def cmd_reconcile(args) -> int:
    r = reconcile(args.source, args.target, args.key)
    if args.json:
        print(json.dumps(r.to_dict(), indent=2, ensure_ascii=False))
        return 0 if r.ok else 1
    print(f"rows: {r.source_rows} in source, {r.target_rows} in target")
    print(f"missing in target: {len(r.missing_in_target)}" + (f"  e.g. {', '.join(r.missing_in_target[:5])}" if r.missing_in_target else ""))
    print(f"unexpected in target: {len(r.unexpected_in_target)}" + (f"  e.g. {', '.join(r.unexpected_in_target[:5])}" if r.unexpected_in_target else ""))
    if r.columns_only_in_source or r.columns_only_in_target:
        print(f"columns only in source: {r.columns_only_in_source}; only in target: {r.columns_only_in_target}")
    for column, count in r.mismatched_cells.items():
        same = r.column_checksums[column]["source"] == r.column_checksums[column]["target"]
        print(f"  {column:<24} {count:>8} cells differ   checksum {'match' if same else 'differs'}")
    print()
    print("tables match" if r.ok else "tables DIFFER")
    return 0 if r.ok else 1
