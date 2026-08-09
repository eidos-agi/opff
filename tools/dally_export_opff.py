#!/usr/bin/env python3
"""Sketch: project an import-class store into a redacted OPFF pack.

This is **not** the pack contract. Real personal databases stay private.
Default mode writes a **demo/redacted** pack from built-in fixtures so CI and
protocol dogfood never need live credentials or balances.

Usage:
    python3 tools/dally_export_opff.py --demo --out /tmp/opff-demo --validate
    python3 tools/dally_export_opff.py --demo --out /tmp/opff-demo --strict

Optional (best-effort, always redacted):
    python3 tools/dally_export_opff.py --db ~/.reeves/dally/dally.sqlite3 --out /tmp/opff-redact --validate

Never prints access tokens. With --db, amounts are zeroed and merchant names hashed.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

# Allow running from repo root without install
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from opff import OKF_VERSION, OPFF_VERSION  # noqa: E402
from opff.dally_export import export_dally_to_opff  # noqa: E402
from opff.validate import validate_path  # noqa: E402


def _write(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def write_demo_pack(out: Path) -> None:
    """Anonymized pack shaped like an import-class handoff (no real money)."""
    pack = "export-demo"
    stale = (date.today() + timedelta(days=30)).isoformat()
    today = date.today().isoformat()

    _write(
        out / "index.md",
        f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: household
opff_id: opff:{pack}:household
title: "Redacted export demo (fictional)"
status: operating
plane: personal
imports: []
non_goals:
  - "live credentials"
  - "real balances"
  - "AIC or Greenmark work data"
verified:
  by: job:dally-export-sketch
  at: {today}
  method: "tools/dally_export_opff.py --demo"
  stale_after: {stale}
---

# Redacted export demo

Produced by the OPFF export sketch. **Not** a real ledger.
""",
    )
    _write(
        out / "log.md",
        f"# Log\n\n- {today} — demo export from tools/dally_export_opff.py\n",
    )
    _write(
        out / "accounts" / "checking.md",
        f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: finance-concept
kind: account
opff_id: opff:{pack}:account:checking
title: "Demo checking (redacted)"
account_class: asset
currency: USD
institution: "Example Bank"
mask: "0000"
source:
  provider: plaid
  account_id: acc_demo_export
  item_id: item_demo_export
balance:
  value: 0
  currency: USD
  as_of: {today}
verified:
  by: job:dally-export-sketch
  at: {today}
  method: "redacted demo — balance forced to 0"
  stale_after: {stale}
---

Import-class account shell. Balances zeroed in export sketch.
""",
    )
    _write(
        out / "accounts" / "expenses.md",
        f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: finance-concept
kind: account
opff_id: opff:{pack}:account:expenses
title: "Expenses"
account_class: expense
currency: USD
verified:
  by: job:dally-export-sketch
  at: {today}
  method: "demo chart"
---
""",
    )
    _write(
        out / "categories" / "uncategorized.md",
        f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: finance-concept
kind: category
opff_id: opff:{pack}:category:uncategorized
title: "Uncategorized"
path: uncategorized
verified:
  by: job:dally-export-sketch
  at: {today}
  method: "demo"
---
""",
    )
    _write(
        out / "transactions" / "demo-txn.md",
        f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: finance-concept
kind: transaction
opff_id: opff:{pack}:txn:demo-1
title: "Demo merchant"
posted_at: {today}
amount:
  value: -1.00
  currency: USD
account: opff:{pack}:account:checking
merchant: DEMO_MERCHANT
status: cleared
category: opff:{pack}:category:uncategorized
source:
  provider: plaid
  transaction_id: txn_demo_export_001
  item_id: item_demo_export
  account_id: acc_demo_export
review:
  status: unreconciled
postings:
  - account: opff:{pack}:account:checking
    amount: {{value: -1.00, currency: USD}}
  - account: opff:{pack}:account:expenses
    amount: {{value: 1.00, currency: USD}}
verified:
  by: job:dally-export-sketch
  at: {today}
  method: "demo transaction"
---
""",
    )


def export_from_sqlite(db: Path, out: Path, *, limit: int = 50, redacted: bool = True) -> int:
    """Project Dally schema into OPFF. Default redacted for non-private use."""
    if not db.is_file():
        print(f"error: db not found: {db}", file=sys.stderr)
        return 2
    try:
        result = export_dally_to_opff(
            db,
            out,
            pack_id="export",
            limit=limit,
            days=90,
            redacted=redacted,
        )
    except Exception as e:
        print(f"error: export failed: {e}", file=sys.stderr)
        return 2
    print(
        f"wrote accounts={result.accounts} txns={result.transactions} "
        f"categories={result.categories} redacted={result.redacted} → {out}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--demo", action="store_true", help="write built-in fictional redacted pack")
    ap.add_argument("--db", type=Path, help="optional local Dally sqlite")
    ap.add_argument("--out", type=Path, required=True, help="output pack directory")
    ap.add_argument("--limit", type=int, default=50, help="max rows when using --db")
    ap.add_argument(
        "--private",
        action="store_true",
        help="with --db, include real amounts/merchants (local only)",
    )
    ap.add_argument("--validate", action="store_true", help="run opff.validate after write")
    ap.add_argument("--strict", action="store_true", help="validate with --strict")
    args = ap.parse_args(argv)

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    if args.db:
        code = export_from_sqlite(
            args.db.resolve(),
            out,
            limit=args.limit,
            redacted=not args.private,
        )
        if code != 0:
            return code
    elif args.demo:
        write_demo_pack(out)
    else:
        ap.error("pass --demo and/or --db")

    if args.validate or args.strict:
        bad = 0
        for rep in validate_path(out, strict=args.strict):
            mark = "FAIL" if rep.errors else ("warn" if rep.problems else "ok  ")
            print(f"{mark}  {rep.path}")
            for x in rep.problems:
                print(f"        {x.level:<5} {x.rule}: {x.detail}")
            if rep.errors:
                bad += 1
        if bad:
            return 1
        print("validate OK")
    print(f"pack: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
