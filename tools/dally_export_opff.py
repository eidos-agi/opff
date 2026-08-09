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
import hashlib
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

# Allow running from repo root without install
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from opff import OKF_VERSION, OPFF_VERSION  # noqa: E402
from opff.validate import validate_path  # noqa: E402


def _hash_id(prefix: str, raw: str) -> str:
    h = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}_{h}"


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


def export_from_sqlite(db: Path, out: Path, *, limit: int = 50) -> int:
    """Best-effort redacted projection. Schema may vary; fail closed with message."""
    if not db.is_file():
        print(f"error: db not found: {db}", file=sys.stderr)
        return 2
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        tables = {
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    except sqlite3.Error as e:
        print(f"error: cannot read db: {e}", file=sys.stderr)
        return 2

    # Prefer known-ish table names; otherwise demo only.
    txn_table = None
    for cand in ("transactions", "txn", "plaid_transactions", "dally_transactions"):
        if cand in tables:
            txn_table = cand
            break
    if txn_table is None:
        print(
            "warn: no recognized transaction table; writing --demo pack instead",
            file=sys.stderr,
        )
        write_demo_pack(out)
        return 0

    cols = {r[1] for r in con.execute(f"PRAGMA table_info({txn_table})").fetchall()}
    # Minimal column sniff
    id_col = next((c for c in ("transaction_id", "txn_id", "id") if c in cols), None)
    if not id_col:
        print("warn: cannot map transaction id column; writing demo pack", file=sys.stderr)
        write_demo_pack(out)
        return 0

    pack = "export-redacted"
    stale = (date.today() + timedelta(days=7)).isoformat()
    today = date.today().isoformat()
    write_demo_pack(out)  # base shell
    # Overwrite face title
    _write(
        out / "index.md",
        f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: household
opff_id: opff:{pack}:household
title: "Redacted SQLite projection (sketch)"
status: reconciling
plane: personal
imports: []
non_goals: ["live credentials", "real balances"]
verified:
  by: job:dally-export-sketch
  at: {today}
  method: "redacted projection from local sqlite (sketch)"
  stale_after: {stale}
---

# Redacted SQLite projection

Amounts zeroed, merchants hashed. Sketch only — confirm schema mapping before relying on this.
""",
    )

    select_cols = [id_col]
    for c in ("posted_at", "date", "merchant_name", "name", "amount", "account_id", "item_id"):
        if c in cols and c not in select_cols:
            select_cols.append(c)
    q = f"SELECT {', '.join(select_cols)} FROM {txn_table} LIMIT ?"
    rows = con.execute(q, (limit,)).fetchall()
    n = 0
    for row in rows:
        d = dict(row)
        raw_tid = str(d.get(id_col) or "")
        tid = _hash_id("txn", raw_tid)
        merchant_raw = str(d.get("merchant_name") or d.get("name") or "unknown")
        merchant = _hash_id("m", merchant_raw)
        item = d.get("item_id")
        item_line = f"\n  item_id: {_hash_id('item', str(item))}" if item else ""
        posted = str(d.get("posted_at") or d.get("date") or today)[:10]
        n += 1
        _write(
            out / "transactions" / f"{tid}.md",
            f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: finance-concept
kind: transaction
opff_id: opff:{pack}:txn:{tid}
title: "Redacted {merchant}"
posted_at: {posted}
amount:
  value: 0
  currency: USD
account: opff:export-demo:account:checking
merchant: {merchant}
status: cleared
source:
  provider: plaid
  transaction_id: {tid}{item_line}
review:
  status: unreconciled
verified:
  by: job:dally-export-sketch
  at: {today}
  method: "redacted — amount forced to 0"
---
""",
        )
    print(f"wrote {n} redacted transaction shell(s) under {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--demo", action="store_true", help="write built-in fictional redacted pack")
    ap.add_argument("--db", type=Path, help="optional local sqlite (always redacted)")
    ap.add_argument("--out", type=Path, required=True, help="output pack directory")
    ap.add_argument("--limit", type=int, default=50, help="max rows when using --db")
    ap.add_argument("--validate", action="store_true", help="run opff.validate after write")
    ap.add_argument("--strict", action="store_true", help="validate with --strict")
    args = ap.parse_args(argv)

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    if args.db:
        code = export_from_sqlite(args.db.resolve(), out, limit=args.limit)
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
