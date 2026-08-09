"""Project a local Dally SQLite DB into an OPFF household pack.

Import-class facts come from Dally (`plaid_transactions`, `source_*`).
Judgment-class fields come from Tally tables in the same DB when present
(`tally_smart_categories`).

Private by default: writes under a user-chosen path. Callers decide redaction.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from . import OKF_VERSION, OPFF_VERSION

_SAFE = re.compile(r"[^a-z0-9._-]+")


def _slug(s: str, fallback: str = "x") -> str:
    s = (s or "").strip().lower()
    s = _SAFE.sub("-", s).strip("-._")
    return s[:64] or fallback


def _today() -> str:
    return date.today().isoformat()


def _stale(days: int = 2) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def _write(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def _yaml_str(s: str) -> str:
    s = str(s).replace('"', '\\"')
    return f'"{s}"'


def _num(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


@dataclass
class ExportResult:
    out: Path
    accounts: int
    transactions: int
    categories: int
    rules: int
    redacted: bool


def export_dally_to_opff(
    db: Path,
    out: Path,
    *,
    pack_id: str = "household",
    limit: int = 500,
    days: int | None = 90,
    redacted: bool = False,
    include_removed: bool = False,
) -> ExportResult:
    """Write an OPFF pack from Dally+Tally tables.

    limit: max transactions (0 = no limit).
    days: only transactions on/after today-days (None = all dates).
    redacted: zero amounts, mask merchants.
    """
    db = db.expanduser().resolve()
    out = out.expanduser().resolve()
    if not db.is_file():
        raise FileNotFoundError(f"dally db not found: {db}")

    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row

    # --- accounts ---
    accounts = list(
        con.execute(
            """
            SELECT a.account_id, a.item_id, a.display_name, a.account_type,
                   i.institution_name
            FROM source_accounts a
            LEFT JOIN source_items i ON i.item_id = a.item_id
            ORDER BY a.display_name
            """
        )
    )
    acct_opff: dict[str, str] = {}
    for a in accounts:
        aid = a["account_id"]
        slug = _slug(a["display_name"] or aid[:8], "account")
        oid = f"opff:{pack_id}:account:{slug}-{_slug(aid[:8])}"
        # uniquify
        base = oid
        n = 2
        while oid in acct_opff.values():
            oid = f"{base}-{n}"
            n += 1
        acct_opff[aid] = oid

    # expense bucket for postings
    expense_oid = f"opff:{pack_id}:account:expenses-unallocated"
    acct_opff["__expenses__"] = expense_oid

    # --- transactions query ---
    where = ["1=1"]
    params: list[Any] = []
    if not include_removed:
        where.append("removed_at IS NULL")
    if days is not None:
        where.append("date >= ?")
        params.append((date.today() - timedelta(days=days)).isoformat())
    sql = f"""
        SELECT transaction_id, item_id, account_id, date, pending, payload_json
        FROM plaid_transactions
        WHERE {' AND '.join(where)}
        ORDER BY date DESC, transaction_id DESC
    """
    if limit and limit > 0:
        sql += f" LIMIT {int(limit)}"
    txns = list(con.execute(sql, params))

    # categories from tally
    cat_rows = {
        r["transaction_id"]: r
        for r in con.execute(
            """
            SELECT transaction_id, merchant_normalized, smart_category,
                   smart_subcategory, spend_type, method, confidence,
                   requires_human, challenge_status
            FROM tally_smart_categories
            """
        )
    }

    # Build category set
    cat_oids: dict[str, str] = {}
    uncategorized = f"opff:{pack_id}:category:uncategorized"
    cat_oids["uncategorized"] = uncategorized

    def cat_for(path: str) -> str:
        key = path.strip().lower() or "uncategorized"
        if key not in cat_oids:
            cat_oids[key] = f"opff:{pack_id}:category:{_slug(key, 'cat')}"
        return cat_oids[key]

    today = _today()
    stale = _stale(2)
    out.mkdir(parents=True, exist_ok=True)

    # wipe prior concept dirs for clean rebuild of this pack path
    for sub in ("accounts", "transactions", "categories", "rules"):
        d = out / sub
        if d.is_dir():
            for f in d.glob("*.md"):
                f.unlink()

    status_face = "operating" if txns and accounts else "importing"
    _write(
        out / "index.md",
        f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: household
opff_id: opff:{pack_id}:household
title: "Personal household (OPFF from Dally)"
status: {status_face}
plane: personal
imports: []
non_goals:
  - "AIC or Greenmark work data"
  - "commit this pack to a public repo"
verified:
  by: job:tally-opff
  at: {today}
  method: "dally sqlite projection via opff.dally_export"
  stale_after: {stale}
---

# Personal household (OPFF)

Built on the mini from the local Dally import rail + Tally smart categories.
**Import facts** stay in `source.*`. **Judgment** lives in `review` / category links.

redacted: {str(redacted).lower()}
transactions_exported: {len(txns)}
accounts: {len(accounts)}
""",
    )
    _write(
        out / "log.md",
        f"# Log\n\n- {today} — tally-opff build from {db.name} "
        f"(limit={limit}, days={days}, redacted={redacted})\n",
    )

    # accounts
    type_map = {
        "depository": "asset",
        "credit": "liability",
        "loan": "liability",
        "investment": "asset",
        "brokerage": "asset",
        "other": "asset",
    }
    for a in accounts:
        aid = a["account_id"]
        oid = acct_opff[aid]
        atype = (a["account_type"] or "other").lower()
        aclass = type_map.get(atype, "asset")
        title = a["display_name"] or aid[:12]
        inst = a["institution_name"] or "unknown"
        if redacted:
            title = f"Account {_slug(aid[:6])}"
            inst = "redacted"
        item_id = (a["item_id"] or "").strip()
        item_line = f"\n  item_id: {_yaml_str(item_id)}" if item_id else ""
        _write(
            out / "accounts" / f"{_slug(oid.split(':')[-1])}.md",
            f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: finance-concept
kind: account
opff_id: {oid}
title: {_yaml_str(title)}
account_class: {aclass}
currency: USD
institution: {_yaml_str(inst)}
source:
  provider: plaid
  account_id: {_yaml_str(aid)}{item_line}
verified:
  by: job:tally-opff
  at: {today}
  method: "from dally source_accounts"
  stale_after: {stale}
---
""",
        )

    _write(
        out / "accounts" / "expenses-unallocated.md",
        f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: finance-concept
kind: account
opff_id: {expense_oid}
title: "Expenses · Unallocated"
account_class: expense
currency: USD
verified:
  by: job:tally-opff
  at: {today}
  method: "posting counterparty bucket"
---
""",
    )

    # transactions
    n_txn = 0
    for row in txns:
        tid = row["transaction_id"]
        try:
            payload = json.loads(row["payload_json"] or "{}")
        except json.JSONDecodeError:
            payload = {}
        amount = _num(payload.get("amount"))
        # Plaid: positive amount is typically money out; OPFF asset leg is -amount.
        currency = str(payload.get("iso_currency_code") or "USD")
        merchant = (
            payload.get("merchant_name")
            or payload.get("name")
            or "unknown"
        )
        merchant = str(merchant)
        if redacted:
            amount = 0.0
            merchant = f"m_{_slug(tid[:8])}"
        asset_amt = -amount
        exp_amt = -asset_amt

        sc = cat_rows.get(tid)
        if sc and sc["smart_category"]:
            path = sc["smart_category"]
            if sc["smart_subcategory"]:
                path = f"{path}.{sc['smart_subcategory']}"
            cat_oid = cat_for(str(path))
            method = str(sc["method"] or "plaid_default")
            if method not in (
                "plaid_default",
                "rule",
                "human",
                "agent_suggested",
            ):
                method = "agent_suggested"
            conf = sc["confidence"]
            requires_human = bool(sc["requires_human"])
            review_status = "needs_human" if requires_human else "unreconciled"
            cat_block = f"""category: {cat_oid}
categorization:
  method: {method}
  confidence: {conf if conf is not None else 0}
  reviewed: false
review:
  status: {review_status}
"""
        else:
            pfc = payload.get("personal_finance_category") or {}
            primary = ""
            if isinstance(pfc, dict):
                primary = str(pfc.get("primary") or pfc.get("detailed") or "")
            if primary:
                cat_oid = cat_for(primary.lower())
                cat_block = f"""category: {cat_oid}
categorization:
  method: plaid_default
  reviewed: false
review:
  status: unreconciled
"""
            else:
                cat_oid = uncategorized
                cat_block = f"""category: {cat_oid}
categorization:
  method: plaid_default
  reviewed: false
review:
  status: unreconciled
"""

        acct_oid = acct_opff.get(row["account_id"], expense_oid)

        pending = bool(row["pending"] or payload.get("pending"))
        tx_status = "pending" if pending else "cleared"
        posted = str(row["date"] or payload.get("date") or today)[:10]
        # Stable unique filename (provider ids are not always filesystem-safe)
        file_slug = hashlib.sha256(tid.encode("utf-8")).hexdigest()[:20]
        n_txn += 1

        item_id = (row["item_id"] or "").strip()
        acct_src = (row["account_id"] or "").strip()
        item_line = f"\n  item_id: {_yaml_str(item_id)}" if item_id else ""
        acct_line = f"\n  account_id: {_yaml_str(acct_src)}" if acct_src else ""
        _write(
            out / "transactions" / f"{file_slug}.md",
            f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: finance-concept
kind: transaction
opff_id: opff:{pack_id}:txn:{file_slug}
title: {_yaml_str(merchant[:80])}
posted_at: {posted}
amount:
  value: {asset_amt}
  currency: {currency}
account: {acct_oid}
merchant: {_yaml_str(merchant[:120])}
status: {tx_status}
{cat_block}source:
  provider: plaid
  transaction_id: {_yaml_str(tid)}{item_line}{acct_line}
  pending: {str(pending).lower()}
postings:
  - account: {acct_oid}
    amount: {{value: {asset_amt}, currency: {currency}}}
  - account: {expense_oid}
    amount: {{value: {exp_amt}, currency: {currency}}}
verified:
  by: job:tally-opff
  at: {today}
  method: "dally plaid_transactions + optional tally_smart_categories"
---
""",
        )

    # categories
    for path, oid in sorted(cat_oids.items(), key=lambda x: x[0]):
        _write(
            out / "categories" / f"{_slug(path)}.md",
            f"""---
okf_version: "{OKF_VERSION}"
opff_version: "{OPFF_VERSION}"
profile: opff
type: finance-concept
kind: category
opff_id: {oid}
title: {_yaml_str(path)}
path: {_yaml_str(path)}
verified:
  by: job:tally-opff
  at: {today}
  method: "from tally_smart_categories / plaid pfc"
---
""",
        )

    return ExportResult(
        out=out,
        accounts=len(accounts) + 1,
        transactions=n_txn,
        categories=len(cat_oids),
        rules=0,
        redacted=redacted,
    )
