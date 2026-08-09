#!/usr/bin/env python3
"""tally-opff — OPFF-powered personal finance operator (judgment face on packs).

Runs entirely on local packs. Default homes (mac-mini personal plane):

  Protocol:  ~/.reeves/opff/src          (git checkout of eidos-agi/opff)
  Pack:      ~/.reeves/opff/packs/live   (private; never commit)
  Dally DB:  ~/.reeves/dally/dally.sqlite3

Commands:
  doctor   — validate pack + print health
  build    — Dally → OPFF pack (import + tally categories)
  status   — face status, review queue counts
  review   — list needs_human / unreconciled transactions
  validate — opff.validate only

This does not replace the full reeves-3 Tally product UI; it is the OPFF
control surface that agents and humans can run when tally-web is down.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from opff import OPFF_VERSION  # noqa: E402
from opff.dally_export import export_dally_to_opff  # noqa: E402
from opff.validate import parse_frontmatter, validate_path  # noqa: E402


def _default_pack() -> Path:
    return Path(
        os.environ.get("OPFF_PACK", Path.home() / ".reeves/opff/packs/live")
    ).expanduser()


def _default_db() -> Path:
    return Path(
        os.environ.get("DALLY_DB", Path.home() / ".reeves/dally/dally.sqlite3")
    ).expanduser()


def cmd_validate(pack: Path, *, strict: bool) -> int:
    bad = 0
    n = 0
    for rep in validate_path(pack, strict=strict):
        n += 1
        mark = "FAIL" if rep.errors else ("warn" if rep.problems else "ok  ")
        # compact: only print non-ok or summary path count
        if rep.errors or rep.problems:
            print(f"{mark}  {rep.path}")
            for x in rep.problems:
                print(f"        {x.level:<5} {x.rule}: {x.detail}")
        if rep.errors:
            bad += 1
    print(f"{n} path(s), {bad} with errors (opff {OPFF_VERSION})")
    return 1 if bad else 0


def cmd_build(args: argparse.Namespace) -> int:
    pack = args.pack
    db = args.db
    print(f"building OPFF pack → {pack}")
    print(f"  dally db: {db}")
    print(f"  limit={args.limit} days={args.days} redacted={args.redacted}")
    try:
        result = export_dally_to_opff(
            db,
            pack,
            pack_id=args.pack_id,
            limit=args.limit,
            days=None if args.days < 0 else args.days,
            redacted=args.redacted,
        )
    except Exception as e:
        print(f"build FAILED: {e}", file=sys.stderr)
        return 2
    print(
        f"  accounts={result.accounts} transactions={result.transactions} "
        f"categories={result.categories}"
    )
    if args.skip_validate:
        return 0
    return cmd_validate(pack, strict=args.strict)


def cmd_status(pack: Path) -> int:
    if not (pack / "index.md").is_file():
        print(f"no pack face at {pack}/index.md — run: tally-opff build", file=sys.stderr)
        return 2
    face = parse_frontmatter((pack / "index.md").read_text(encoding="utf-8"))
    review = Counter()
    methods = Counter()
    n_txn = 0
    for f in sorted((pack / "transactions").glob("*.md")) if (pack / "transactions").is_dir() else []:
        fm = parse_frontmatter(f.read_text(encoding="utf-8", errors="replace"))
        n_txn += 1
        rev = fm.get("review") if isinstance(fm.get("review"), dict) else {}
        review[str(rev.get("status") or "missing")] += 1
        catz = fm.get("categorization") if isinstance(fm.get("categorization"), dict) else {}
        methods[str(catz.get("method") or "none")] += 1
    n_acct = len(list((pack / "accounts").glob("*.md"))) if (pack / "accounts").is_dir() else 0
    n_cat = len(list((pack / "categories").glob("*.md"))) if (pack / "categories").is_dir() else 0
    print("tally-opff status")
    print(f"  pack:     {pack}")
    print(f"  title:    {face.get('title')}")
    print(f"  status:   {face.get('status')}  plane={face.get('plane')}")
    print(f"  opff:     {face.get('opff_version')}")
    print(f"  accounts: {n_acct}  transactions: {n_txn}  categories: {n_cat}")
    print("  review:")
    for k, v in sorted(review.items()):
        print(f"    {k}: {v}")
    print("  categorization.method:")
    for k, v in sorted(methods.items()):
        print(f"    {k}: {v}")
    return 0


def cmd_review(pack: Path, *, status_filter: str | None, limit: int) -> int:
    if not (pack / "transactions").is_dir():
        print("no transactions/", file=sys.stderr)
        return 2
    shown = 0
    for f in sorted((pack / "transactions").glob("*.md")):
        fm = parse_frontmatter(f.read_text(encoding="utf-8", errors="replace"))
        rev = fm.get("review") if isinstance(fm.get("review"), dict) else {}
        rs = str(rev.get("status") or "")
        if status_filter and rs != status_filter:
            continue
        if not status_filter and rs not in ("needs_human", "unreconciled"):
            continue
        amt = fm.get("amount") if isinstance(fm.get("amount"), dict) else {}
        print(
            f"{rs:14}  {fm.get('posted_at')}  {amt.get('value')} {amt.get('currency')}  "
            f"{fm.get('merchant')}"
        )
        print(f"               {fm.get('opff_id')}")
        shown += 1
        if limit and shown >= limit:
            break
    print(f"({shown} shown)")
    return 0


def cmd_doctor(pack: Path, db: Path, *, strict: bool) -> int:
    print(f"tally-opff doctor (opff {OPFF_VERSION})")
    print(f"  pack: {pack}  exists={pack.is_dir()}")
    print(f"  dally: {db}  exists={db.is_file()}")
    if not pack.is_dir() or not (pack / "index.md").is_file():
        print("  FAIL: no pack — run tally-opff build")
        return 1
    code = cmd_validate(pack, strict=strict)
    cmd_status(pack)
    if code == 0:
        print("doctor OK")
    else:
        print("doctor FAIL")
    return code


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tally-opff", description=__doc__)
    ap.add_argument(
        "--pack",
        type=Path,
        default=_default_pack(),
        help="OPFF pack directory (default: ~/.reeves/opff/packs/live)",
    )
    ap.add_argument(
        "--db",
        type=Path,
        default=_default_db(),
        help="Dally sqlite path",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_doc = sub.add_parser("doctor", help="validate + status")
    p_doc.add_argument("--strict", action="store_true")

    p_b = sub.add_parser("build", help="Dally → OPFF pack")
    p_b.add_argument("--limit", type=int, default=500, help="max txns (0=all)")
    p_b.add_argument("--days", type=int, default=90, help="lookback days (-1=all)")
    p_b.add_argument("--redacted", action="store_true", help="zero amounts / mask merchants")
    p_b.add_argument("--pack-id", default="household")
    p_b.add_argument("--strict", action="store_true")
    p_b.add_argument("--skip-validate", action="store_true")

    sub.add_parser("status", help="review queue summary")
    sub.add_parser("validate", help="opff.validate only").add_argument(
        "--strict", action="store_true"
    )

    p_r = sub.add_parser("review", help="list open review items")
    p_r.add_argument(
        "--status",
        choices=["needs_human", "unreconciled", "reconciled"],
        default=None,
    )
    p_r.add_argument("--limit", type=int, default=40)

    args = ap.parse_args(argv)
    pack = args.pack.expanduser()
    db = args.db.expanduser()

    if args.cmd == "doctor":
        return cmd_doctor(pack, db, strict=args.strict)
    if args.cmd == "build":
        return cmd_build(args)
    if args.cmd == "status":
        return cmd_status(pack)
    if args.cmd == "validate":
        return cmd_validate(pack, strict=args.strict)
    if args.cmd == "review":
        return cmd_review(pack, status_filter=args.status, limit=args.limit)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
